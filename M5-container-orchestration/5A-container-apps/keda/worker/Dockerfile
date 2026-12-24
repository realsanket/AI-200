FROM python:3.13-slim

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY worker.py .

# Print each line as it happens, so the container's logs show it right away.
ENV PYTHONUNBUFFERED=1

CMD ["python", "worker.py"]
