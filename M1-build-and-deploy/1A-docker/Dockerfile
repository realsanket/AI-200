FROM python:3.13-slim

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# A setup script. RUN runs it while the image is built, not when a container starts.
COPY setup_script.py .
RUN python setup_script.py

# The tag this image is built with, shown on the page.
ARG IMAGE_TAG=dev
ENV IMAGE_TAG=$IMAGE_TAG

EXPOSE 8000
# CMD is the command a container runs when it starts.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:app"]
