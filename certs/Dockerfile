FROM alpine:3.22

ENV CA_DIR=/ca \
    CERTS_DIR=/certs \
    CA_CERT_DAYS=3650 \
    SERVICE_CERT_DAYS=365 \
    RENEW_BEFORE_DAYS=30 \
    SERVICE_UID=10001

RUN apk add --no-cache openssl

COPY generate-certs.sh /usr/local/bin/generate-certs.sh
RUN sed -i 's/\r$//' /usr/local/bin/generate-certs.sh \
    && chmod +x /usr/local/bin/generate-certs.sh

CMD ["generate-certs.sh"]
