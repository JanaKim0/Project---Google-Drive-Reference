#!/bin/sh
set -eu

if [ -f "$TLS_CERT_FILE" ] && [ -f "$TLS_KEY_FILE" ]; then
    echo "TLS: koristi se postojeći sertifikat $TLS_CERT_FILE"
    exit 0
fi

if [ -f "$TLS_CERT_FILE" ] || [ -f "$TLS_KEY_FILE" ]; then
    echo "TLS: nedostaje sertifikat ili privatni ključ ($TLS_CERT_FILE, $TLS_KEY_FILE)" >&2
    exit 1
fi

mkdir -p "$(dirname "$TLS_CERT_FILE")" "$(dirname "$TLS_KEY_FILE")"

openssl req -x509 -nodes \
    -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days "$TLS_CERT_DAYS" \
    -subj "/CN=$TLS_CERT_HOST" \
    -addext "subjectAltName=DNS:$TLS_CERT_HOST,IP:127.0.0.1" \
    -keyout "$TLS_KEY_FILE" \
    -out "$TLS_CERT_FILE"

chmod 600 "$TLS_KEY_FILE"
chmod 644 "$TLS_CERT_FILE"

echo "TLS: napravljen samopotpisani sertifikat za $TLS_CERT_HOST ($TLS_CERT_FILE)"
