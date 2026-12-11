FROM nginx:1.30-alpine

ENV USERS_SERVICE_ADDRESS=users-service:8001 \
    FILES_SERVICE_ADDRESS=files-service:8002 \
    NOTIFICATIONS_SERVICE_ADDRESS=notifications-service:8003 \
    CORS_ALLOWED_ORIGIN=http://localhost:5173 \
    AUTH_RATE_LIMIT=10r/m \
    AUTH_RATE_LIMIT_BURST=5 \
    API_RATE_LIMIT=300r/m \
    API_RATE_LIMIT_BURST=100 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1

COPY nginx.conf /etc/nginx/templates/default.conf.template

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/health || exit 1