# AI Web Scraper

A simple full-stack application that takes a webpage URL, scrapes its content, and uses AI to summarize it. Paste a URL in the browser, and the backend fetches the page, extracts the readable text, sends it to a **free** AI API, and returns a short summary that is displayed nicely on screen.

```
[ Browser UI ]  --POST /api/summarize { url }-->  [ Flask + BeautifulSoup ]
        ^                                                  |
        |                                          scraped text
        |                                                  v
        +-------------- summary JSON ----------  [ Groq / Gemini (FREE) ]
```

---

## Task Requirements → How This Project Meets Them

| Requirement | Implementation in this repo |
|---|---|
| **Frontend:** simple UI with a URL input field and a "Summarize" button | `frontend/index.html` — custom-styled input, button, "try an example" helper, and result card |
| **Backend:** API endpoint that receives the URL | `POST /api/summarize` in `backend/app.py` accepts `{ "url": "..." }` |
| **Scraping:** backend visits URL, extracts main text (basic HTML only) | `requests` + `BeautifulSoup` strip scripts/nav/footers and pull the main article text |
| **AI Integration:** pass scraped text to a FREE AI API | [Groq](https://console.groq.com/keys) (`openai/gpt-oss-120b`, default) or [Google Gemini](https://aistudio.google.com/app/apikey) (`gemini-2.0-flash`). No paid OpenAI key is used |
| **Display:** show summary nicely + "Loading..." state | Result card with title, summary, word count, model, source link; animated progress bar while processing |
| **Submission:** public GitHub repo + README with local run steps and `.env` location + live link | This README; repo and live links are listed at the bottom |

**Stack used:** Python 3.10+ / Flask backend, hand-written HTML/CSS/vanilla JS frontend (no UI framework), no database required, deployed as a single service on Railway.

---

## Features

- Clean, responsive UI with URL input, **Summarize** button, and a **Loading...** progress bar.
- Backend strips scripts, styles, navigation, footers, and other non-content tags.
- Uses a **free AI provider** — Groq (default) or Gemini — switchable with one environment variable.
- Returns the summary, page title, word count, provider, and model used.
- Deployed as a **single service**: Flask serves both the API and the static frontend.
- Basic safety: http(s) only, localhost/private IPs blocked, 3 MB HTML cap, 12k-character AI input cap.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Flask, flask-cors, BeautifulSoup4, requests, python-dotenv |
| AI | Groq (`openai/gpt-oss-120b`) or Gemini (`gemini-2.0-flash`) — both free tiers |
| Frontend | Hand-written HTML5, CSS3, vanilla JavaScript (ES6+), Google Fonts (Newsreader, IBM Plex Mono, DM Sans) — no UI framework |
| Deployment | Railway (Procfile + Gunicorn); also works on Render / Fly.io |

## Project Structure

```
AI Web Scraper/
├── backend/
│   ├── __init__.py
│   ├── app.py              # Flask API + static frontend hosting
│   └── requirements.txt
├── frontend/
│   ├── index.html          # UI: input, button, loading state, result card
│   ├── styles.css
│   └── app.js              # fetch call + loading/result/error handling
├── app.py                  # root entrypoint for builders: gunicorn app:app
├── requirements.txt        # root dependency list for builders (same packages as backend/requirements.txt)
├── runtime.txt             # pins Python 3.13.2 for Railway/Railpack
├── .env.example            # copy to .env — see section 2
├── .gitignore
├── Procfile                # gunicorn app:app ...
└── README.md
```

---

## 1. Get a FREE AI API key

**Option A — Groq (default, recommended):**
1. Go to <https://console.groq.com/keys> and sign in (Google/GitHub works).
2. Click **Create API Key**, give it a name, and copy it (starts with `gsk_...`).

**Option B — Google Gemini:**
1. Go to <https://aistudio.google.com/app/apikey> and sign in.
2. Click **Create API key** and copy it.

---

## 2. Where to put the `.env` file (AI API key)

Put a file named **`.env` in the project root** — the same folder that contains `backend/`, `frontend/`, and this README:

```
C:\Users\lawre\OneDrive\Desktop\myproject\AI Web Scraper\.env
```

(If you prefer, `backend/.env` also works — the app checks both locations.)

Copy the example and edit it:

```powershell
cd "C:\Users\lawre\OneDrive\Desktop\myproject\AI Web Scraper"
Copy-Item .env.example .env
notepad .env
```

macOS / Linux:

```bash
cp .env.example .env
nano .env
```

Fill in **one** provider. For Groq (the default):

```env
AI_PROVIDER=groq
GROQ_API_KEY=gsk_your_real_key_here
GROQ_MODEL=openai/gpt-oss-120b
```

Or for Gemini:

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=your_real_gemini_key_here
GEMINI_MODEL=gemini-2.0-flash
```

> `.env` is git-ignored — never commit your real key. Only `.env.example` is committed.

---

## 3. Run the BACKEND locally

From the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

> On Windows, `python` may point to a broken Microsoft Store shortcut. Use `py` (the Python launcher) as shown above. On macOS/Linux, use `python3` and `source .venv/bin/activate`.

The API runs at **http://localhost:5000**. Verify it (PowerShell 5.1 — use `Invoke-RestMethod`, since `curl` is an alias for `Invoke-WebRequest`):

```powershell
Invoke-RestMethod http://localhost:5000/api/health | ConvertTo-Json
# { "ok": true, "status": "running" }
```

Test the summarize endpoint directly:

```powershell
Invoke-RestMethod -Uri http://localhost:5000/api/summarize -Method Post `
  -ContentType "application/json" `
  -Body '{"url":"https://en.wikipedia.org/wiki/Web_scraping"}' | ConvertTo-Json
```

---

## 4. Run the FRONTEND locally

**Option A (easiest — recommended):** With the backend running, open **http://localhost:5000**. Flask serves `frontend/index.html` directly — only one server, no CORS issues.

**Option B (separate static server):** With the backend still running:

```powershell
npx serve frontend -l 8080
```

Open **http://localhost:8080**. No code changes needed: `app.js` detects localhost on a different port and calls `http://localhost:5000/api/summarize` automatically (CORS is enabled).

You can also double-click `frontend/index.html` — the JS falls back to `http://localhost:5000/api/summarize` when opened via `file://`.

---

## API Reference

### `POST /api/summarize`

Request:

```json
{ "url": "https://example.com/article" }
```

Success response:

```json
{
  "ok": true,
  "url": "https://example.com/article",
  "title": "Example Article",
  "summary": "This article explains ...",
  "provider": "groq",
  "model": "openai/gpt-oss-120b",
  "word_count": 842,
  "char_count": 5310
}
```

Error response:

```json
{ "ok": false, "error": "Could not extract enough readable text from that page." }
```

### `GET /api/health`

```json
{ "ok": true, "status": "running" }
```

---

## 5. Deploy

### Railway (recommended — matches this project's stack)

1. Push this folder to a **public GitHub repository**.
2. Go to <https://railway.app> → **New Project** → **Deploy from GitHub repo** → select it.
3. Railway detects the root `app.py` / `requirements.txt` as a Python app and installs dependencies from `requirements.txt`.
4. In the service's **Variables** tab, add:
   - `AI_PROVIDER=groq`
   - `GROQ_API_KEY=<your key>`
   - `GROQ_MODEL=openai/gpt-oss-120b` (optional — this is the default)
5. Deploy, then go to **Settings → Networking → Generate Domain** to get a public URL.
6. Open the URL: the UI is at `/`, the API at `/api/summarize`.

Start command (from `Procfile`):

```
web: gunicorn app:app --bind 0.0.0.0:$PORT --timeout 120
```

### Render / Fly.io

Use the same start command above and set the same environment variables. Both platforms serve the frontend and API from this single service.

---

## Submission details

- **Public GitHub repository (portfolio):** https://github.com/rorensdeyb/AI_WebScraper
- **Deployment repository (Railway):** https://github.com/rencetolentino10302004-ai/task001
- **Live demo:** `PENDING — add your deployed URL here (e.g. https://task001.up.railway.app)`

> After deploying, replace the line above with your real live link, then commit and push the change:
> ```powershell
> git add README.md
> git commit -m "Add live demo link"
> git push
> ```

---

## Notes / limitations

- Simple HTML scraping only: JavaScript-rendered pages and bot-protected sites may return little or no text (the app reports this clearly).
- Some sites block automated requests — try a different public article page.
- Free-tier rate limits apply; provider errors are shown in the UI instead of failing silently.
- Groq retires models periodically (e.g. `llama-3.3-70b-versatile` in Aug 2026). The backend auto-detects `model_not_found` and retries with an available model; you can also set any current model via `GROQ_MODEL`.
- No paid OpenAI key is used anywhere.

## License

MIT — free to use and modify.
