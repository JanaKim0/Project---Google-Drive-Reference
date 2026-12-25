#!/bin/sh
set -eu
umask 077

CA_KEY="$CA_DIR/ca.key"
CA_CERT="$CA_DIR/ca.crt"
RENEW_BEFORE_SECONDS=$((RENEW_BEFORE_DAYS * 24 * 60 * 60))

create_ca() {
    if [ -f "$CA_KEY" ] && [ -f "$CA_CERT" ]; then
        echo "CA: koristi se postojeći sertifikat"
        return
    fi

    if [ -f "$CA_KEY" ] || [ -f "$CA_CERT" ]; then
        echo "CA: nedostaje sertifikat ili privatni ključ u $CA_DIR" >&2
        exit 1
    fi

    mkdir -p "$CA_DIR"

    cat > /tmp/ca.cnf <<CONFIG
[req]
prompt = no
distinguished_name = subject
x509_extensions = extensions

[subject]
CN = GDrive Internal CA

[extensions]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
CONFIG

    openssl req -x509 -nodes \
        -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -days "$CA_CERT_DAYS" \
        -config /tmp/ca.cnf \
        -keyout "$CA_KEY" \
        -out "$CA_CERT"

    echo "CA: napravljen novi sertifikacioni autoritet"
}

# Sertifikat je ispravan ako ga je izdao naš CA, odgovara ključu i ne ističe uskoro.
is_valid() {
    [ -f "$1/service.key" ] && [ -f "$1/service.crt" ] && [ -f "$1/ca.crt" ] || return 1
    cmp -s "$CA_CERT" "$1/ca.crt" || return 1
    openssl verify -CAfile "$CA_CERT" "$1/service.crt" > /dev/null 2>&1 || return 1
    openssl x509 -in "$1/service.crt" -noout -checkend "$RENEW_BEFORE_SECONDS" > /dev/null || return 1
    [ "$(openssl x509 -in "$1/service.crt" -noout -pubkey)" = "$(openssl pkey -in "$1/service.key" -pubout)" ]
}

# $1 - naziv servisa, $2 - namena sertifikata, $3 - korisnik koji sme da čita ključ
create_service_cert() {
    name="$1"
    usage="$2"
    owner="$3"
    dir="$CERTS_DIR/$name"

    if is_valid "$dir"; then
        echo "$name: koristi se postojeći sertifikat"
        return
    fi

    mkdir -p "$dir"

    openssl req -new -nodes \
        -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -subj "/CN=$name" \
        -keyout "$dir/service.key" \
        -out "/tmp/$name.csr"

    cat > "/tmp/$name.cnf" <<CONFIG
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = $usage
subjectAltName = DNS:$name, DNS:localhost, IP:127.0.0.1
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
CONFIG

    openssl x509 -req \
        -in "/tmp/$name.csr" \
        -CA "$CA_CERT" -CAkey "$CA_KEY" \
        -days "$SERVICE_CERT_DAYS" \
        -extfile "/tmp/$name.cnf" \
        -out "$dir/service.crt"

    cp "$CA_CERT" "$dir/ca.crt"

    chmod 755 "$dir"
    chmod 644 "$dir/service.crt" "$dir/ca.crt"
    chmod 600 "$dir/service.key"
    chown "$owner:$owner" "$dir/service.key"

    echo "$name: napravljen novi sertifikat"
}

create_ca
create_service_cert users-service "serverAuth, clientAuth" "$SERVICE_UID"
create_service_cert files-service "serverAuth, clientAuth" "$SERVICE_UID"
create_service_cert notifications-service "serverAuth, clientAuth" "$SERVICE_UID"
create_service_cert gateway "clientAuth" 0
