"""
AI Web Scraper - Flask backend API.

Endpoints:
    GET  /api/health      -> health check
    POST /api/summarize   -> { "url": "https://..." } -> scraped text + AI summary

In production this same app also serves the static frontend in ../frontend,
so a single Railway/Render deploy hosts both the UI and the API.
"""

import ipaddress
import os
import re
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, abort, jsonify, request, send_from_directory
from flask_cors import CORS

# Load .env from the project root and/or backend folder (whichever exists).
try:
    from dotenv import load_dotenv

    BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
    ROOT_DIR = os.path.dirname(BACKEND_DIR)
    load_dotenv(os.path.join(ROOT_DIR, ".env"))
    load_dotenv(os.path.join(BACKEND_DIR, ".env"))
except ImportError:  # python-dotenv is optional in production if env vars are injected
    BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
    ROOT_DIR = os.path.dirname(BACKEND_DIR)

FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")

MAX_HTML_BYTES = 3 * 1024 * 1024  # don't download more than 3 MB of HTML
MAX_TEXT_CHARS = 12_000  # keep AI input well inside free-tier token limits

SYSTEM_PROMPT = (
    "You are a concise web-page summarizer. Summarize the given page text in 3 to 5 "
    "short sentences, capturing the main topic and the most useful takeaways. Use clear, "
    "plain language. Do not mention that the text was scraped, do not add facts that are "
    "not in the text, and do not include headings or markdown — just the summary."
)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

# Groq retires models periodically (e.g. llama-3.3-70b-versatile in Aug 2026).
# If the configured model is gone, fall back to the first still-available one.
PREFERRED_GROQ_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
)

app = Flask(__name__, static_folder=None)
CORS(app)  # allows opening frontend/index.html directly during local development


class ScrapeError(Exception):
    """Raised when a page cannot be fetched or parsed."""


class AIServiceError(Exception):
    """Raised when the AI provider is misconfigured or fails."""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def validate_url(raw_url):
    """Normalize and validate a user-supplied URL (basic SSRF guard)."""
    raw = (raw_url or "").strip()
    if not raw:
        raise ValueError("Please enter a URL.")
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = "https://" + raw

    parsed = urlparse(raw)
    host = parsed.hostname
    if parsed.scheme not in ("http", "https") or not host:
        raise ValueError("Enter a valid http(s) URL, e.g. https://example.com/article.")

    if host.lower() in ("localhost", "localhost.localdomain") or host.lower().endswith(".localhost"):
        raise ValueError("Localhost URLs are not allowed.")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None  # a normal domain name, fine
    if ip and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved):
        raise ValueError("Private or local IP addresses are not allowed.")

    return parsed.geturl()


def fetch_html(url):
    """Fetch raw HTML with a browser-like User-Agent and a hard size cap."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 AIWebScraper/1.0"
        ),
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }
    try:
        resp = requests.get(
            url, headers=headers, timeout=(5, 20), stream=True, allow_redirects=True
        )
    except requests.exceptions.RequestException as exc:
        raise ScrapeError(f"Could not reach that URL: {exc}") from exc

    if resp.status_code >= 400:
        raise ScrapeError(f"The webpage returned HTTP {resp.status_code}.")

    content_type = resp.headers.get("Content-Type", "").lower()
    if content_type and "html" not in content_type and "text" not in content_type:
        raise ScrapeError("That URL does not look like an HTML/text page.")

    chunks, total = [], 0
    for chunk in resp.iter_content(8192):
        total += len(chunk)
        if total > MAX_HTML_BYTES:
            break
        chunks.append(chunk)

    raw = b"".join(chunks)
    encoding = resp.encoding or resp.apparent_encoding or "utf-8"
    return raw.decode(encoding, errors="replace")


DROP_TAGS = {
    "script", "style", "noscript", "nav", "footer", "header", "aside",
    "form", "svg", "iframe", "button", "select", "template", "figure",
}


def extract_text(html):
    """Return (page title, cleaned main text)."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    for name in DROP_TAGS:
        for tag in soup.find_all(name):
            tag.decompose()

    # Prefer the real content container when present.
    container = None
    for selector in ("article", "main", "[role=main]", "#content", ".content",
                     ".post", ".article", "body"):
        node = soup.select_one(selector)
        if node and len(node.get_text(" ", strip=True)) > 200:
            container = node
            break
    if container is None:
        container = soup.body or soup

    text = container.get_text("\n", strip=True)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if len(line) >= 3]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return title, text[:MAX_TEXT_CHARS]


def friendly_api_error(provider, resp):
    """Turn a raw provider error body into one readable sentence."""
    try:
        payload = resp.json()
        error = payload.get("error", payload)
        message = error.get("message") if isinstance(error, dict) else str(error)
        message = message or str(payload)
    except ValueError:
        message = resp.text[:300]
    return f"{provider} API error (HTTP {resp.status_code}): {message}"


def list_groq_models(key):
    """Return the model IDs currently available to this key."""
    try:
        resp = requests.get(
            GROQ_MODELS_URL,
            headers={"Authorization": f"Bearer {key}"},
            timeout=(5, 30),
        )
    except requests.exceptions.RequestException:
        return []
    if resp.status_code != 200:
        return []
    return [item["id"] for item in resp.json().get("data", [])]


def summarize_groq(text, key, model):
    """Return (summary, model actually used). Auto-recovers from retired model IDs."""
    def call(selected_model):
        payload = {
            "model": selected_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Page text:\n\n" + text},
            ],
            "temperature": 0.3,
            "max_tokens": 1024,
        }
        if "gpt-oss" in selected_model:
            payload["reasoning_effort"] = "low"
        return requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
            timeout=(5, 60),
        )

    resp = call(model)
    if resp.status_code == 404 and "model_not_found" in resp.text.lower():
        available = list_groq_models(key)
        fallback = next((m for m in PREFERRED_GROQ_MODELS if m in available), None)
        if fallback and fallback != model:
            resp = call(fallback)
            model = fallback

    if resp.status_code != 200:
        raise AIServiceError(friendly_api_error("Groq", resp))

    message = resp.json()["choices"][0]["message"]
    content = (message.get("content") or "").strip()
    if not content:  # reasoning models sometimes put output in "reasoning"
        content = (message.get("reasoning") or "").strip()
    if not content:
        raise AIServiceError("Groq returned an empty summary — try again or change the model.")
    return content, model


def summarize_gemini(text, key, model):
    payload = {
        "contents": [{"parts": [{"text": SYSTEM_PROMPT + "\n\nPage text:\n\n" + text}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 500},
    }
    resp = requests.post(
        f"{GEMINI_BASE}/{model}:generateContent?key={key}",
        json=payload,
        timeout=(5, 60),
    )
    if resp.status_code != 200:
        raise AIServiceError(friendly_api_error("Gemini", resp))
    return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def summarize(text):
    """Dispatch to the configured FREE AI provider. Returns (summary, provider, model)."""
    provider = os.getenv("AI_PROVIDER", "groq").strip().lower()

    if provider == "groq":
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise AIServiceError("GROQ_API_KEY is not set. Add it to your .env file (see README).")
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        summary, used_model = summarize_groq(text, key, model)
        return summary, "groq", used_model

    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise AIServiceError("GEMINI_API_KEY is not set. Add it to your .env file (see README).")
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        return summarize_gemini(text, key, model), "gemini", model

    raise AIServiceError("AI_PROVIDER must be 'groq' or 'gemini'.")


# --------------------------------------------------------------------------- #
# API routes
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health():
    return jsonify(ok=True, status="running")


@app.post("/api/summarize")
def api_summarize():
    data = request.get_json(silent=True) or {}

    try:
        url = validate_url(data.get("url", ""))
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400

    try:
        html = fetch_html(url)
        title, text = extract_text(html)
    except ScrapeError as exc:
        return jsonify(ok=False, error=str(exc)), 400

    if len(text.strip()) < 50:
        return jsonify(
            ok=False, error="Could not extract enough readable text from that page."
        ), 422

    try:
        summary, provider, model = summarize(text)
    except AIServiceError as exc:
        return jsonify(ok=False, error=str(exc)), 502
    except (requests.exceptions.RequestException, KeyError, IndexError) as exc:
        return jsonify(ok=False, error=f"AI service response was unexpected: {exc}"), 502

    return jsonify(
        ok=True,
        url=url,
        title=title,
        summary=summary,
        provider=provider,
        model=model,
        word_count=len(text.split()),
        char_count=len(text),
    )


# --------------------------------------------------------------------------- #
# Serve the frontend when deployed as a single service
# --------------------------------------------------------------------------- #
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    if not path:
        path = "index.html"
    target = os.path.abspath(os.path.join(FRONTEND_DIR, path))
    try:
        inside = os.path.commonpath([FRONTEND_DIR, target]) == FRONTEND_DIR
    except ValueError:
        inside = False
    if not inside or not os.path.isfile(target):
        # Unknown extension -> 404; unknown path -> SPA-style index fallback.
        if os.path.splitext(path)[1]:
            abort(404)
        target = os.path.join(FRONTEND_DIR, "index.html")
    return send_from_directory(FRONTEND_DIR, os.path.relpath(target, FRONTEND_DIR))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
