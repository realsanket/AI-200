FROM python:3.13-slim

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# The tag this image is built with, shown by /config.
ARG IMAGE_TAG=dev
ENV IMAGE_TAG=$IMAGE_TAG

EXPOSE 8000
# --access-logfile - writes one line per request to the console, which is what the log stream shows.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "app:app"]
