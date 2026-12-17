"""Deployment entrypoint.

The application lives in backend/app.py. This root-level file exists so
builders such as Railway's Railpack can detect a Python app and so the
start command can simply be ``gunicorn app:app``.
"""

import os

from backend.app import app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
