# Konfiguracija sistema

Nijedna adresa, port, vremensko ograničenje ni pristupni podatak nije zapisan u izvornom kodu. Sve vrednosti se zadaju **promenljivama okruženja**, pa se ponašanje sistema menja bez izmene koda – samo izmenom konfiguracionog fajla i ponovnim pokretanjem komponente.

## 1. Gde se čuva konfiguracija

| Fajl | Za koga | Kada se koristi | U git-u |
|---|---|---|---|
| `<servis>/.env` | Users, Files, Notifications | lokalno pokretanje (`uvicorn`) | ne |
| `<servis>/.env.docker` | Users, Files, Notifications | pokretanje u Docker-u | ne |
| `.env` (koren projekta) | Docker Compose | pristupni podaci za RustFS (deli se sa Files servisom) | ne |
| `gateway/Dockerfile` (`ENV`) | API Gateway | podrazumevane vrednosti; menjaju se sa `-e` ili u `docker-compose.yml` | da (bez tajnih podataka) |
| `frontend/.env.local` | klijentska aplikacija | lokalno pokretanje (`npm run dev`) | ne |
| `docker-compose.yml` (`args`) | klijentska aplikacija | izgradnja Docker image-a | da |

U git-u se čuvaju samo šabloni `.env.example` i `.env.docker.example` sa izmišljenim vrednostima. Pravi fajl se pravi kopiranjem šablona i upisivanjem stvarnih vrednosti.

**Tajni podaci** (označeni sa 🔒 u tabelama) nalaze se samo u fajlovima koji nisu u git-u i nikada se ne ugrađuju u Docker image (`.dockerignore` isključuje `.env`).

## 2. Provera konfiguracije pri pokretanju

Svaki servis pri pokretanju proverava **sve** parametre (`app/env.py`, `app/config.py`). Ako neki nedostaje ili ima neispravnu vrednost, servis se ne pokreće i ispisuje spisak svih grešaka:

```
Konfiguracija servisa Files nije ispravna:
  - S3_SECURE: mora biti true ili false (zadato: 'yes')
  - S3_READ_TIMEOUT_SECONDS: vrednost nije zadata
Proverite .env (lokalno pokretanje) ili .env.docker (Docker).
```

Vrednosti tajnih parametara se nikada ne ispisuju. U Docker-u se poruka vidi komandom `docker compose logs <servis>`.

## 3. Users servis

| Parametar | Značenje | Primer | Provera |
|---|---|---|---|
| `PORT` | port servera (samo Docker) | `8001` | – |
| `MONGO_URI` | adresa MongoDB-a | `mongodb://localhost:27017` | počinje sa `mongodb://` |
| `MONGO_DB_NAME` | naziv baze | `users_db` | obavezan |
| `VERIFICATION_TOKEN_EXPIRE_MINUTES` | trajanje linka za potvrdu naloga | `1440` (1 dan) | ceo broj ≥ 1 |
| `OTP_EXPIRE_MINUTES` | trajanje koda za prijavu | `5` | ceo broj ≥ 1 |
| `OTP_MAX_ATTEMPTS` | broj pokušaja unosa koda | `5` | ceo broj ≥ 1 |
| `PASSWORD_MIN_AGE_MINUTES` | najkraće vreme pre ponovne promene lozinke | `1440` (1 dan) | ceo broj ≥ 0, manji od `PASSWORD_MAX_AGE_MINUTES` |
| `PASSWORD_MAX_AGE_MINUTES` | rok važenja lozinke | `86400` (60 dana) | ceo broj ≥ 1 |
| `PASSWORD_EXPIRY_WARNING_MINUTES` | koliko ranije se prikazuje upozorenje o isteku | `10080` (7 dana) | ceo broj ≥ 0, manji od `PASSWORD_MAX_AGE_MINUTES` |
| `PASSWORD_RESET_EXPIRE_MINUTES` | trajanje linka za resetovanje lozinke | `15` | ceo broj ≥ 1 |
| `MAGIC_LINK_EXPIRE_MINUTES` | trajanje magičnog linka za prijavu | `15` | ceo broj ≥ 1 |
| 🔒 `JWT_SECRET` | ključ za potpisivanje JWT tokena | – | najmanje 32 karaktera (HS256 zahteva ključ od 256 bita) |
| `JWT_ALGORITHM` | algoritam potpisa | `HS256` | samo `HS256`, `HS384`, `HS512` |
| `JWT_EXPIRE_MINUTES` | trajanje tokena posle prijave | `60` | ceo broj ≥ 1 |
| `SMTP_HOST` | adresa mail servera | `localhost` / `mailpit` | obavezan |
| `SMTP_PORT` | port mail servera | `1025` | 1–65535 |
| `SMTP_FROM` | adresa pošiljaoca | `no-reply@drive-reference.local` | imejl adresa |
| `SMTP_TIMEOUT_SECONDS` | najduže čekanje mail servera | `10` | broj > 0 |
| `FRONTEND_URL` | adresa klijenta (za linkove u imejlovima) | `http://localhost:5173` | počinje sa `http://` ili `https://` |
| `DEFAULT_STORAGE_QUOTA_BYTES` | kvota novog korisnika | `1073741824` (1 GB) | ceo broj ≥ 1 |
| `MAX_STORAGE_QUOTA_BYTES` | najveća kvota koja se može zatražiti | `10737418240` (10 GB) | ceo broj, veći od `DEFAULT_STORAGE_QUOTA_BYTES` |
| `USER_RATE_LIMIT_REQUESTS` | najveći broj zahteva jednog korisnika u vremenskom prozoru | `120` | ceo broj ≥ 1 |
| `USER_RATE_LIMIT_WINDOW_SECONDS` | trajanje vremenskog prozora za ograničenje | `60` | 1–3600 |
| 🔒 `INTERNAL_API_KEY` | ključ za interne endpointe (Files → Users) | – | najmanje 16 karaktera |

## 4. Files servis

| Parametar | Značenje | Primer | Provera |
|---|---|---|---|
| `PORT` | port servera (samo Docker) | `8002` | – |
| `MONGO_URI` | adresa MongoDB-a | `mongodb://localhost:27017` | počinje sa `mongodb://` |
| `MONGO_DB_NAME` | naziv baze | `files_db` | obavezan |
| `USERS_SERVICE_URL` | adresa Users servisa | `http://localhost:8001` / `http://users-service:8001` | počinje sa `http://` ili `https://` |
| `USERS_SERVICE_TIMEOUT_SECONDS` | najduže čekanje Users servisa | `3` | broj > 0 |
| `S3_ENDPOINT` | adresa object store-a (RustFS) | `localhost:9000` / `rustfs:9000` | `host:port`, bez `http://` |
| 🔒 `S3_ACCESS_KEY` | korisničko ime za RustFS | – | obavezan |
| 🔒 `S3_SECRET_KEY` | lozinka za RustFS | – | obavezan |
| `S3_BUCKET` | naziv bucket-a | `files` | obavezan |
| `S3_SECURE` | HTTPS ka object store-u | `false` | `true` ili `false` |
| `S3_CONNECT_TIMEOUT_SECONDS` | najduže čekanje na povezivanje | `3` | broj > 0 |
| `S3_READ_TIMEOUT_SECONDS` | najduže čekanje na prenos | `60` | broj > 0 |
| `MAX_UPLOAD_SIZE_BYTES` | najveća veličina datoteke | `104857600` (100 MB) | ceo broj ≥ 1 |
| `ALLOWED_FILE_EXTENSIONS` | dozvoljeni tipovi datoteka, odvojeni zarezom | `pdf,txt,csv,md,rtf,doc,docx,xls,xlsx,ppt,pptx,odt,ods,odp,jpg,jpeg,png,gif,webp,bmp,mp3,wav,mp4,zip,7z` | bar jedan; samo tipovi iz `app/file_types.py` |
| 🔒 `INTERNAL_API_KEY` | ključ za interne endpointe Users servisa | – | najmanje 16 karaktera |

## 5. Notifications servis

| Parametar | Značenje | Primer | Provera |
|---|---|---|---|
| `PORT` | port servera (samo Docker) | `8003` | – |
| `CASSANDRA_HOSTS` | adrese Cassandra čvorova, razdvojene zarezom | `127.0.0.1` / `cassandra` | bar jedna adresa |
| `CASSANDRA_PORT` | port Cassandre | `9042` | 1–65535 |
| `CASSANDRA_CONNECT_TIMEOUT_SECONDS` | najduže čekanje na povezivanje | `5` | broj > 0 |
| `CASSANDRA_KEYSPACE` | naziv keyspace-a | `notifications` | mala slova, cifre i `_` (ugrađuje se u CQL naredbu) |
| `USERS_SERVICE_URL` | adresa Users servisa | `http://localhost:8001` | počinje sa `http://` ili `https://` |
| `USERS_SERVICE_TIMEOUT_SECONDS` | najduže čekanje Users servisa | `3` | broj > 0 |

## 6. API Gateway

Vrednosti se pri pokretanju kontejnera ubacuju u `gateway/nginx.conf` (šablon sa `${...}`).

| Parametar | Značenje | Podrazumevano |
|---|---|---|
| `USERS_SERVICE_ADDRESS` | adresa Users servisa | `users-service:8001` |
| `FILES_SERVICE_ADDRESS` | adresa Files servisa | `files-service:8002` |
| `NOTIFICATIONS_SERVICE_ADDRESS` | adresa Notifications servisa | `notifications-service:8003` |
| `CORS_ALLOWED_ORIGIN` | jedina adresa klijenta kojoj je dozvoljen pristup | `http://localhost:5173` |
| `AUTH_RATE_LIMIT` | ograničenje zahteva za prijavu i resetovanje lozinke | `10r/m` |
| `AUTH_RATE_LIMIT_BURST` | dozvoljeni kratkotrajni višak zahteva | `5` |
| `API_RATE_LIMIT` | ograničenje zahteva po IP adresi za sve ostale API putanje | `300r/m` |
| `API_RATE_LIMIT_BURST` | dozvoljeni kratkotrajni višak zahteva za API putanje | `100` |
| `TLS_CERT_FILE` | putanja do TLS sertifikata u kontejneru | `/etc/nginx/certs/gateway.crt` |
| `TLS_KEY_FILE` | putanja do privatnog ključa u kontejneru | `/etc/nginx/certs/gateway.key` |
| `TLS_CERT_HOST` | naziv računara u samopotpisanom sertifikatu | `localhost` |
| `TLS_CERT_DAYS` | rok važenja samopotpisanog sertifikata (dani) | `365` |

Ako sertifikat i ključ ne postoje, Gateway pri pokretanju pravi samopotpisani sertifikat. Sertifikat i ključ se ne čuvaju u git-u (vidi `docs/zastita-podataka-u-prenosu.md`).

Više o pokretanju Gateway-a: `docs/docker.md`, odeljak 4.

## 7. Klijentska aplikacija

| Parametar | Značenje | Primer |
|---|---|---|
| `VITE_API_URL` | adresa API Gateway-a (HTTPS) | `https://localhost:8000` |

Vrednost se ugrađuje u aplikaciju **pri izgradnji** (`npm run build`), a ne pri pokretanju. Za Docker se zadaje kao build parametar u `docker-compose.yml`.

## 8. Docker Compose (`.env` u korenu projekta)

| Parametar | Značenje |
|---|---|
| 🔒 `RUSTFS_ACCESS_KEY` | korisničko ime za RustFS; Compose ga prosleđuje i RustFS-u i Files servisu (`S3_ACCESS_KEY`) |
| 🔒 `RUSTFS_SECRET_KEY` | lozinka za RustFS; prosleđuje se i Files servisu (`S3_SECRET_KEY`) |

Ako vrednosti nisu zadate, `docker compose up` se ne pokreće i ispisuje koji parametar nedostaje.

## 9. Parametri koji moraju biti usklađeni

| Parametri | Pravilo |
|---|---|
| `INTERNAL_API_KEY` (Users) i `INTERNAL_API_KEY` (Files) | ista vrednost, inače Files ne može da rezerviše prostor (otpremanje vraća 503) |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` (Files) i pristupni podaci RustFS-a | isti; u Docker Compose-u se automatski uzimaju iz korenskog `.env` |
| `CORS_ALLOWED_ORIGIN` (Gateway) i adresa klijenta | ista adresa, inače pregledač blokira zahteve |
| `VITE_API_URL` (klijent) i port Gateway-a | klijent mora slati zahteve na adresu Gateway-a, preko `https://` |
| `FRONTEND_URL` (Users) i adresa klijenta | ista adresa, inače linkovi u imejlovima ne rade |
| `MAX_UPLOAD_SIZE_BYTES` (Files) i `client_max_body_size` (Gateway, `101m`) | Gateway mora propuštati nešto veće zahteve od najveće datoteke |

## 10. Kako se menja konfiguracija

**Lokalno pokretanje**
1. Izmeniti vrednost u `<servis>/.env`.
2. Zaustaviti i ponovo pokrenuti `uvicorn` (opcija `--reload` prati samo izmene `.py` fajlova, ne i `.env`).

**Docker Compose**
1. Izmeniti vrednost u `<servis>/.env.docker` ili u korenskom `.env`.
2. Pokrenuti `docker compose up -d` – Compose ponovo pravi samo kontejnere čija se konfiguracija promenila.

**API Gateway** – dodati promenljivu u odeljak `environment` servisa `gateway` u `docker-compose.yml`, pa `docker compose up -d`.

**Klijentska aplikacija** – promeniti `VITE_API_URL` i ponovo izgraditi image: `docker compose up -d --build frontend`.

U svim slučajevima izvorni kod ostaje nepromenjen.