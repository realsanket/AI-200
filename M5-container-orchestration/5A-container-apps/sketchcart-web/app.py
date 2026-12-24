"""SketchCart's web app: one small page that shows which version, which setting and which replica answered.

It shows the version, the tag the image was built with, a message and whether a secret arrived (both from the environment),
and the host name of the instance that answered, so you can tell replicas apart.

Both images of this section are built from this folder. In a real project the version changes because the code changes;
here the build argument APP_VERSION stands in for that, so one folder gives you 1.0 and 2.0.
"""
import html
import os
import socket

from flask import Flask

VERSION = os.environ.get("APP_VERSION", "1.0")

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
  <p>Version: {html.escape(VERSION)}</p>
  <p>Image tag: {html.escape(image_tag)}</p>
  <p>Message: {html.escape(message)}</p>
  <p>Secret set: {secret_set}</p>
  <p>Answered by: {html.escape(socket.gethostname())}</p>
</body>
</html>"""


@app.get("/health")
def health():
    return {"status": "ok"}
