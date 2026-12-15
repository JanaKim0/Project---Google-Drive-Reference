# Project - Google Drive Reference

Platforma za čuvanje, organizaciju i deljenje datoteka, po uzoru na Google Drive, izgrađena u mikroservisnoj arhitekturi.

Projekat je rađen za Fakultet tehničkih nauka u Novom Sadu i obuhvata četiri predmeta: Servisno orijentisane arhitekture, NoSQL baze podataka, Informacionu bezbednost i Metodologije razvoja softvera.

**Autori:** Jana Kim, Sofija Kim

## Arhitektura

| Komponenta | Uloga | Tehnologija | Port |
|---|---|---|---|
| API Gateway | jedinstvena ulazna tačka, rutiranje, HTTPS | nginx | `8000` |
| Users servis | registracija, prijava (OTP, magični link), JWT, kvota | Python, FastAPI, MongoDB | `8001` |
| Files servis | folderi, datoteke, verzije | Python, FastAPI, MongoDB, RustFS (S3) | `8002` |
| Notifications servis | obaveštenja korisnika | Python, FastAPI, Cassandra | `8003` |
| Klijentska aplikacija | korisnički interfejs | React, Vite | `5173` |

Klijent komunicira samo sa API Gateway-om. Svaki servis ima svoju bazu, a servisi međusobno komuniciraju preko REST API-ja.

## Pokretanje

**Preduslov:** Docker i Docker Compose.

1. U korenu projekta napraviti `.env` na osnovu `.env.example`.
2. U svakom servisu napraviti `.env.docker` na osnovu `.env.docker.example`.
3. Pokrenuti:

```bash
docker compose up -d --build
```

4. U pregledaču otvoriti `https://localhost:8000/health` i prihvatiti samopotpisani sertifikat.
5. Aplikacija je dostupna na `http://localhost:5173`.

Pristigli imejlovi (OTP, linkovi) vide se u Mailpit-u na `http://localhost:8025`.
