FROM python:3.13-slim

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# The tag this image is built with, and the version the page shows. Both come from build arguments,
# so one folder builds every image of this section.
ARG IMAGE_TAG=dev
ARG APP_VERSION=1.0
ENV IMAGE_TAG=$IMAGE_TAG APP_VERSION=$APP_VERSION

EXPOSE 8000
# --access-logfile - writes one line per request to the console, which kubectl logs shows.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--threads", "4", "--access-logfile", "-", "app:app"]
