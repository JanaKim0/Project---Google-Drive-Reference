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

Komunikacija Gateway-a sa servisima odvija se unutar Docker mreže. Sertifikati za nju opisani su u odeljku 6.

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

## 4. Osetljivi parametri i HTTP metode

Osetljivi podaci se nikada ne šalju kao parametri u URL-u, jer se URL upisuje u logove servera, istoriju pregledača i zaglavlje `Referer`. Šalju se u telu `POST` zahteva (JSON) ili u zaglavlju `Authorization`.

| Podatak | Endpoint | Metoda | Gde se šalje |
|---|---|---|---|
| Lozinka | `/api/users/register`, `/api/users/login` | `POST` | telo zahteva |
| OTP kod | `/api/users/login/verify` | `POST` | telo zahteva |
| Stara i nova lozinka | `/api/users/users/me/password` | `POST` | telo zahteva |
| Token za potvrdu naloga | `/api/users/verify` | `POST` | telo zahteva |
| Token za resetovanje lozinke i nova lozinka | `/api/users/password-reset/confirm` | `POST` | telo zahteva |
| Token magičnog linka | `/api/users/login/magic-link/verify` | `POST` | telo zahteva |
| Pristupni token (JWT) | svi endpointi koji zahtevaju prijavu | sve | zaglavlje `Authorization: Bearer ...` |
| Pristupni token (JWT) u odgovoru | `/api/users/login/verify`, `/api/users/login/magic-link/verify` | `POST` | telo odgovora |

`GET` zahtevi služe samo za čitanje i u URL-u sadrže samo neosetljive parametre (`limit`, `offset`, `sort`, `order`, `status`) i identifikatore. Izmene stanja idu preko `POST` i `PATCH`.

**Linkovi u imejlovima.** Token se u linku nalazi iza znaka `#`, na primer `http://localhost:5173/verify#token=...` (isto za `/reset-password` i `/magic-login`). Deo URL-a iza `#` pregledač nikada ne šalje serveru, pa token ne završava u logovima klijentske aplikacije ni Gateway-a. Stranica pročita token, odmah ga ukloni iz adresne linije i istorije pregledača, a zatim ga šalje u telu `POST` zahteva. Token je jednokratan i u bazi se čuva samo njegov heš.

**Keširanje.** Gateway u sve odgovore dodaje `Cache-Control: no-store`, pa pregledač i posrednici ne čuvaju tokene, lične podatke ni sadržaj datoteka.

**Dozvoljene metode.** Gateway prihvata samo `GET`, `HEAD`, `POST`, `PATCH` i `OPTIONS`. Za ostale metode (`PUT`, `DELETE`, `TRACE`...) odgovara `405` (`{"detail":"Metoda nije dozvoljena."}`) i zahtev ne prosleđuje servisima. Ako se postojećoj putanji pošalje pogrešna metoda (npr. `GET /api/users/login`), servis odgovara `405`, pa se lozinka ne može poslati u URL-u.

## 5. Provera

```
curl -k -i https://localhost:8000/health
curl -i http://localhost:8000/health
curl -k -i -X DELETE https://localhost:8000/api/files/items/1
```

Prva komanda vraća `200` i zaglavlja `Strict-Transport-Security` i `Cache-Control: no-store`, druga `301` sa `Location: https://localhost:8000/health`, a treća `405`.

## 6. Interni sertifikati

Servisi imaju svoje sertifikate, da bi mogli da potvrde identitet jedni drugima. Izdaje ih naš interni sertifikacioni autoritet (CA). Servis veruje samo sertifikatima koje je potpisao taj CA.

Sertifikate pravi kontejner `certs` (skripta `certs/generate-certs.sh`). Pokreće se pre servisa, napravi sertifikate i ugasi se. Nema pristup mreži.

- **CA** – važi 10 godina i sme samo da potpisuje sertifikate servisa.
- **Sertifikat servisa** – važi godinu dana i izdat je za naziv servisa u Docker mreži, na primer `users-service`.
- **Gateway** – ima samo klijentski sertifikat, jer on poziva servise, a oni njega ne pozivaju.

Svaki servis ima svoj volume i u njemu tri fajla:

| Fajl | Čemu služi |
|---|---|
| `service.key` | privatni ključ servisa, čita ga samo taj servis |
| `service.crt` | sertifikat servisa |
| `ca.crt` | sertifikat CA, za proveru drugih servisa |

Privatni ključ CA je u posebnom volume-u `internal-ca` i nijedan servis nema pristup njemu. Zato servis koji je provaljen ne može da napravi lažan sertifikat. Ključevi se ne nalaze u git-u ni u Docker image-ima.

**Obnavljanje.** Pri svakom `docker compose up` skripta proverava sertifikate. Ispravni se ne menjaju, a novi se prave ako sertifikat nedostaje, ističe za manje od 30 dana ili ga nije izdao naš CA.

**Provera:**

```
docker compose logs certs
docker compose exec users-service ls -l /certs
```
