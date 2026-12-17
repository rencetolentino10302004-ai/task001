/* Frontend logic for the AI Web Scraper. */

// Default: relative path (Flask serves UI + API together in production).
// Local exceptions: file:// or a separate static server on another port
// both talk to the Flask backend on http://localhost:5000.
const API_URL = (() => {
  if (location.protocol === "file:") return "http://localhost:5000/api/summarize";
  if (location.hostname === "localhost" && location.port && location.port !== "5000") {
    return "http://localhost:5000/api/summarize";
  }
  return "/api/summarize";
})();
const EXAMPLE_URL = "https://en.wikipedia.org/wiki/Web_scraping";

const urlInput = document.getElementById("urlInput");
const summarizeBtn = document.getElementById("summarizeBtn");
const exampleBtn = document.getElementById("exampleBtn");
const alertBox = document.getElementById("alertBox");
const loading = document.getElementById("loading");
const result = document.getElementById("result");
const resultTitle = document.getElementById("resultTitle");
const resultSummary = document.getElementById("resultSummary");
const resultMeta = document.getElementById("resultMeta");
const sourceLink = document.getElementById("sourceLink");
const copyBtn = document.getElementById("copyBtn");

let lastSummary = "";

function hideAll() {
  alertBox.hidden = true;
  result.hidden = true;
  loading.hidden = true;
}

function showError(message) {
  alertBox.textContent = message;
  alertBox.hidden = false;
}

function setBusy(busy) {
  summarizeBtn.disabled = busy;
  document.querySelector(".btn-label").textContent = busy ? "Working..." : "Summarize";
  loading.hidden = !busy;
}

async function summarize() {
  hideAll();
  const url = urlInput.value.trim();
  if (!url) {
    showError("Please paste a URL first.");
    urlInput.focus();
    return;
  }

  setBusy(true);
  try {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await response.json();

    if (!response.ok || !data.ok) {
      showError(data.error || `Request failed (HTTP ${response.status}).`);
      return;
    }

    lastSummary = data.summary || "";
    resultTitle.textContent = data.title || "Webpage summary";
    resultSummary.textContent = lastSummary;
    resultMeta.textContent =
      `${data.word_count || 0} words extracted  •  AI: ${data.provider || "unknown"}` +
      (data.model ? ` (${data.model})` : "");
    sourceLink.href = data.url;
    copyBtn.textContent = "Copy";
    result.hidden = false;
  } catch (err) {
    showError(
      "Could not connect to the backend. If you opened this page directly, " +
      "make sure the Flask server is running on http://localhost:5000."
    );
  } finally {
    setBusy(false);
  }
}

summarizeBtn.addEventListener("click", summarize);
urlInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") summarize();
});
exampleBtn.addEventListener("click", () => {
  urlInput.value = EXAMPLE_URL;
  urlInput.focus();
});
copyBtn.addEventListener("click", async () => {
  if (!lastSummary) return;
  try {
    await navigator.clipboard.writeText(lastSummary);
    copyBtn.textContent = "Copied!";
  } catch (_) {
    copyBtn.textContent = "Select text to copy";
  }
});
