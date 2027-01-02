FROM nginx:1.30-alpine

ENV USERS_SERVICE_ADDRESS=users-service:8001 \
    FILES_SERVICE_ADDRESS=files-service:8002 \
    NOTIFICATIONS_SERVICE_ADDRESS=notifications-service:8003 \
    CORS_ALLOWED_ORIGIN=http://localhost:5173 \
    AUTH_RATE_LIMIT=10r/m \
    AUTH_RATE_LIMIT_BURST=5 \
    API_RATE_LIMIT=300r/m \
    API_RATE_LIMIT_BURST=100 \
    TLS_CERT_FILE=/etc/nginx/certs/gateway.crt \
    TLS_KEY_FILE=/etc/nginx/certs/gateway.key \
    TLS_CERT_HOST=localhost \
    TLS_CERT_DAYS=365 \
    INTERNAL_CERTS_DIR=/etc/nginx/internal-certs \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1

RUN apk add --no-cache openssl \
    && mkdir /logs \
    && chmod 700 /logs

COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY generate-cert.sh /docker-entrypoint.d/05-generate-cert.sh
RUN sed -i 's/\r$//' /docker-entrypoint.d/05-generate-cert.sh \
    && chmod +x /docker-entrypoint.d/05-generate-cert.sh

EXPOSE 443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q --no-check-certificate -O /dev/null https://127.0.0.1/health || exit 1
