FROM python:3.13-slim

WORKDIR /app

# The packages first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Each print reaches the container's console log at once instead of waiting in a buffer.
ENV PYTHONUNBUFFERED=1
# The name this service has in Application Insights (its cloud role name).
ENV OTEL_SERVICE_NAME=backend

EXPOSE 8000
# Four threads, so one slow request does not hold up the others.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--threads", "4", "app:app"]
