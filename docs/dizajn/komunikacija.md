# Komunikacija između servisa

Klijentska aplikacija šalje zahteve samo API Gateway-u, a on ih prosleđuje servisima. Servisi međusobno komuniciraju sinhrono, preko REST API-ja.

Sva ova komunikacija ide preko HTTPS-a. Servisi pri tome proveravaju sertifikate jedni drugih (vidi `docs/zastita-podataka-u-prenosu.md`).

## Sinhrona komunikacija

Koristimo je kada servis ne može da nastavi bez odgovora.

**Provera tokena.** Files i Notifications ne proveravaju token sami, već pozivaju `GET /users/me` u Users servisu. Zato odjava odmah važi u svim servisima.

**Provera kvote.** Files poziva interne endpointe Users servisa:
- `POST /internal/users/{user_id}/storage/reserve` – rezerviše prostor pre otpremanja
- `POST /internal/users/{user_id}/storage/release` – oslobađa prostor ako otpremanje ne uspe ili je nova verzija manja
- `PUT /internal/users/{user_id}/storage/usage` – postavlja tačno zauzeće ako oslobađanje ranije nije uspelo

Interni endpointi traže ključ `X-Internal-Api-Key` i nisu dostupni preko Gateway-a.

**Provera rada.** Files i Notifications u svom `/health` proveravaju i da li radi Users servis.

## Otpremanje datoteke

1. Files proverava token kod Users servisa.
2. Files proverava folder, naziv i datoteku.
3. Files rezerviše prostor kod Users servisa.
4. Sadržaj se čuva u RustFS-u, a podaci o datoteci u MongoDB-u.
5. Ako neki korak ne uspe, prethodni se poništavaju.

## Kada servis ne radi

- Na odgovor Users servisa se čeka najviše 3 sekunde.
- Ako Users ne odgovori, korisnik dobija `503`. Zahtev se nikad ne propušta bez provere tokena.
- Ako nema dovoljno prostora, korisnik dobija `507`.
- Rezervacija se ne ponavlja automatski, jer bi se prostor mogao rezervisati dva puta.

## Asinhrona komunikacija – planirano

Koristila bi se kada servis ne mora da čeka odgovor, na primer za obaveštenja i analitiku. Servis bi objavio događaj preko NATS-a, a drugi servisi bi ga obradili kada stignu. Tako ugašen servis ne bi blokirao ostale.

- Files bi objavljivao događaje o folderima i datotekama.
- Sharing bi objavljivao događaje o deljenju.
- Notifications bi na osnovu njih pravio obaveštenja, a Analytics istoriju i analitiku.
