FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8002 \
    TLS_CERT_FILE=/certs/service.crt \
    TLS_KEY_FILE=/certs/service.key \
    TLS_CA_FILE=/certs/ca.crt

WORKDIR /service

RUN useradd --create-home --uid 10001 app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

USER app

EXPOSE ${PORT}

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, ssl, urllib.request; \
context = ssl.create_default_context(cafile=os.environ['TLS_CA_FILE']); \
context.load_cert_chain(os.environ['TLS_CERT_FILE'], os.environ['TLS_KEY_FILE']); \
urllib.request.urlopen('https://localhost:' + os.environ['PORT'] + '/health', timeout=3, context=context)"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --ssl-certfile \"$TLS_CERT_FILE\" --ssl-keyfile \"$TLS_KEY_FILE\" --ssl-ca-certs \"$TLS_CA_FILE\" --ssl-cert-reqs 2"]
