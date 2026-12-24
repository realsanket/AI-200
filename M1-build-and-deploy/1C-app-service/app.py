"""SketchCart's web app: the small home page of our made-up online shop, used in every container section.

It shows the version of the code, the tag the image was built with, a message, whether a secret arrived (the message and
the secret both come from the environment) and which instance answered.

Needs: Flask (requirements.txt).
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
    image_tag = os.environ.get("IMAGE_TAG", "not built as an image")
    message = os.environ.get("APP_MESSAGE", "not set")
    secret_set = "yes" if os.environ.get("APP_SECRET") else "no"
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>SketchCart</title></head>
<body style="font-family: system-ui, sans-serif; margin: 3rem">
  <h1>SketchCart</h1>
  <p>Version: {VERSION}</p>
  <p>Image tag: {html.escape(image_tag)}</p>
  <p>Message: {html.escape(message)}</p>
  <p>Secret set: {secret_set}</p>
  <p>Answered by: {html.escape(socket.gethostname())}</p>
</body>
</html>"""


@app.get("/health")
def health():
    return {"status": "ok"}
