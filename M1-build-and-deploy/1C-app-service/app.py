"""The hosted version API: the version page with three endpoints.

  /        the version, the welcome message (APP_MESSAGE) and which instance answered
  /health  {"status": "ok"}: what a health check calls
  /config  the non-sensitive settings, and whether a secret is configured (never its value)

Needs: Flask (requirements.txt). Settings come from the environment: APP_MESSAGE, APP_SECRET, IMAGE_TAG.
Run:   flask --app app run --port 8000
"""
import html
import os
import socket

from flask import Flask

VERSION = "1.0"  # the code's own version: it changes when the code changes

app = Flask(__name__)


@app.get("/")
def home():
    message = os.environ.get("APP_MESSAGE", "Welcome")
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Version page</title></head>
<body style="font-family: system-ui, sans-serif; margin: 3rem">
  <h1>Version {VERSION}</h1>
  <p>{html.escape(message)}</p>
  <p>Answered by: {html.escape(socket.gethostname())}</p>
</body>
</html>"""


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/config")
def config():
    return {
        "version": VERSION,
        "image_tag": os.environ.get("IMAGE_TAG", "not built as an image"),
        "app_message": os.environ.get("APP_MESSAGE", "not set"),
        "secret_set": bool(os.environ.get("APP_SECRET")),  # whether it exists, never what it is
    }
