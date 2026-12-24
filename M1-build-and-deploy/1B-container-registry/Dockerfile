# The base image. Python from Docker Hub by default; the base-image lab passes the base built in your own registry.
ARG BASE_IMAGE=python:3.13-slim
FROM ${BASE_IMAGE}

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# The tag this image is built with, shown on the page.
ARG IMAGE_TAG=dev
ENV IMAGE_TAG=$IMAGE_TAG

EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:app"]
