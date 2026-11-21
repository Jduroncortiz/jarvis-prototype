FROM python:3.12-slim

WORKDIR /app
COPY requirements.ops.txt .
RUN pip install --no-cache-dir -r requirements.ops.txt
COPY deploy/ops_dashboard.py .

EXPOSE 8444
CMD ["sh", "-c", "if [ -f /run/secrets/jarvis-tls-cert ] && [ -f /run/secrets/jarvis-tls-key ]; then uvicorn ops_dashboard:app --host 0.0.0.0 --port 8444 --ssl-certfile /run/secrets/jarvis-tls-cert --ssl-keyfile /run/secrets/jarvis-tls-key; else uvicorn ops_dashboard:app --host 0.0.0.0 --port 8444; fi"]
