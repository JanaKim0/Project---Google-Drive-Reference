# Zaštita podataka u prenosu

Klijentska aplikacija komunicira sa API Gateway-om isključivo preko **HTTPS** protokola. Lozinke, OTP kodovi, tokeni i sadržaj datoteka putuju šifrovano, pa ih niko na mreži ne može pročitati ni izmeniti.

## 1. HTTPS na API Gateway-u

| Podešavanje | Vrednost |
|---|---|
| Adresa | `https://localhost:8000` (port u kontejneru `443`) |
| Protokoli | samo TLS 1.2 i TLS 1.3 (SSL, TLS 1.0 i TLS 1.1 su odbijeni) |
| Šifre | samo ECDHE razmena ključeva (forward secrecy) sa AES-GCM ili ChaCha20-Poly1305 |
| Session tickets | isključeni |
| HSTS | `Strict-Transport-Security: max-age=31536000` u svim odgovorima |

Zahtev poslat preko `http://` na port Gateway-a ne obrađuje se, već se odgovara preusmerenjem `301` na istu adresu sa `https://`. Klijentska aplikacija uvek šalje zahteve na `https://` adresu (`VITE_API_URL`), pa se podaci nikada ne šalju nešifrovano.

Komunikacija Gateway-a sa servisima odvija se unutar Docker mreže i nije deo ovog zahteva.

## 2. Sertifikat

Za lokalni razvoj koristi se **samopotpisani sertifikat**:

- pravi ga skripta `gateway/generate-cert.sh` pri pokretanju kontejnera, pre pokretanja nginx-a, samo ako sertifikat i ključ ne postoje;
- ključ je ECDSA P-256, sertifikat važi `TLS_CERT_DAYS` dana (podrazumevano 365) i izdat je za `TLS_CERT_HOST` (podrazumevano `localhost`) i `127.0.0.1`;
- privatni ključ ima prava `600` i nikada ne napušta kontejner;
- sertifikat i ključ čuvaju se u Docker volume-u `gateway-certs`, pa ostaju isti posle ponovnog pokretanja; ne nalaze se u git-u ni u Docker image-u.

Ako postoji samo sertifikat ili samo ključ, Gateway se ne pokreće i ispisuje grešku.

**Novi sertifikat:** obrisati volume (`docker compose down`, pa `docker volume rm <projekat>_gateway-certs`) i ponovo pokrenuti sistem.

**Sopstveni sertifikat** (npr. izdat od sertifikacionog tela): u volume ili folder montiran na `/etc/nginx/certs` staviti `gateway.crt` i `gateway.key`, ili putanje zadati promenljivama `TLS_CERT_FILE` i `TLS_KEY_FILE`. Tada se samopotpisani sertifikat ne pravi.

## 3. Prihvatanje sertifikata u pregledaču

Samopotpisanom sertifikatu pregledač ne veruje automatski. Pre prvog korišćenja klijentske aplikacije:

1. Otvoriti `https://localhost:8000/health`.
2. Na upozorenju izabrati „Napredno“ → „Nastavi na localhost (nebezbedno)“.
3. Prikazuje se `{"status":"ok","service":"api-gateway"}`; zatim otvoriti klijentsku aplikaciju `http://localhost:5173`.

Bez ovog koraka pregledač blokira zahteve aplikacije ka API-ju. Postupak se ponavlja samo kada se napravi novi sertifikat.

## 4. Provera

```
curl -k -i https://localhost:8000/health
curl -i http://localhost:8000/health
```

Prva komanda vraća `200` i zaglavlje `Strict-Transport-Security`, a druga `301` sa `Location: https://localhost:8000/health`.
