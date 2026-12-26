FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY webhook.py .

# Runs with /var/run/docker.sock mounted in docker-compose so it can inspect & restart containers
EXPOSE 8080

ENTRYPOINT ["python", "webhook.py"]
