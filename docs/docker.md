# Pokretanje sistema u Docker kontejnerima

Svaka komponenta sistema radi u zasebnom kontejneru. Kontejneri su povezani u zajedničku Docker mrežu `gdrive` i jedni druge pronalaze po nazivu kontejnera (`mongo`, `cassandra`, `users-service`...).

| Komponenta | Image | Port na računaru |
|---|---|---|
| MongoDB | `mongo:7.0.48` | 27017 |
| Cassandra | `cassandra:5.0.9` | 9042 |
| RustFS (object store) | `rustfs/rustfs:1.0.7` | 9000, 9001 |
| Mailpit (mail server) | `axllent/mailpit:v1.34.0` | 1025, 8025 |
| Users servis | `gdrive-users-service` | 8001 |
| Files servis | `gdrive-files-service` | 8002 |
| Notifications servis | `gdrive-notifications-service` | 8003 |
| API Gateway | `gdrive-gateway` | 8000 |
| Klijentska aplikacija | `gdrive-frontend` | 5173 |

Sve komande se pokreću iz korenskog foldera projekta.

## Pokretanje preko Docker Compose-a

Ceo sistem se može pokrenuti jednom komandom pomoću `docker-compose.yml` u korenu projekta.

### Priprema

- U korenu projekta napraviti lokalni fajl `.env` na osnovu `.env.example` i upisati pristupne podatke za RustFS. Docker Compose ih prosleđuje i RustFS-u i Files servisu.
- U svakom servisu napraviti lokalni fajl `.env.docker` na osnovu `.env.docker.example` (videti odeljak 3).

Fajlovi `.env` i `.env.docker` se ne čuvaju u git-u.

### Pokretanje i zaustavljanje

```
docker compose up -d --build
```

Komponente se pokreću redom: prvo baze podataka, zatim servisi (tek kada su baze spremne), pa Gateway (kada su servisi spremni) i na kraju klijentska aplikacija. Prvo pokretanje traje nekoliko minuta, najduže se čeka Cassandra.

```
docker compose ps
```

Sve komponente treba da imaju status `(healthy)`. Ako neki kontejner prestane da radi, Docker ga automatski ponovo pokreće.

Gateway radi samo preko HTTPS-a i pri prvom pokretanju sam pravi samopotpisani sertifikat (čuva se u volume-u `gateway-certs`). Pre prvog korišćenja klijentske aplikacije treba u pregledaču otvoriti `https://localhost:8000/health` i prihvatiti upozorenje o sertifikatu, inače pregledač blokira zahteve ka API-ju (vidi `docs/zastita-podataka-u-prenosu.md`).

```
docker compose logs users-service
docker compose down
```

`docker compose down` zaustavlja i briše kontejnere, a podaci ostaju sačuvani u volume-ima. Za brisanje i podataka:

```
docker compose down -v
```

Posle izmene koda servisa ili klijentske aplikacije ponovo se pokreće `docker compose up -d --build`.

### Administrator

Registracija uvek pravi običnog korisnika. Administratorska uloga se dodeljuje postojećem, potvrđenom nalogu:

1. Registrovati nalog preko klijentske aplikacije i potvrditi ga linkom iz imejla (Mailpit).
2. Dodeliti ulogu:

```
docker compose exec users-service python -m app.make_admin <imejl>
```

Lozinka se ne prosleđuje skripti i ne čuva se u kodu. Dodela uloge se beleži u audit log (`ADMIN_ROLE_GRANTED`). Posle toga se na početnoj strani prikazuje link „Administracija“.

### Test notifikacije

```
docker compose exec notifications-service python -m app.seed <id_korisnika>
```

Ispod je opisano pokretanje svake komponente kao zasebnog kontejnera, bez Docker Compose-a.

## 1. Mreža

```
docker network create gdrive
```

## 2. Baze podataka

Za svaku bazu je navedena tačna verzija image-a i imenovani volume, tako da podaci ostaju sačuvani i kada se kontejner obriše i ponovo napravi.

```
docker run -d --name mongo --network gdrive -p 27017:27017 -v gdrive-mongo-data:/data/db mongo:7.0.48
```

```
docker run -d --name cassandra --network gdrive -p 9042:9042 -e MAX_HEAP_SIZE=512M -e HEAP_NEWSIZE=128M -v gdrive-cassandra-data:/var/lib/cassandra cassandra:5.0.9
```

```
docker run -d --name rustfs --network gdrive -p 9000:9000 -p 9001:9001 -e RUSTFS_ACCESS_KEY=<korisnik> -e RUSTFS_SECRET_KEY=<lozinka> -v gdrive-rustfs-data:/data rustfs/rustfs:1.0.7
```

```
docker run -d --name mailpit --network gdrive -p 1025:1025 -p 8025:8025 -e MP_DATABASE=/data/mailpit.db -v gdrive-mailpit-data:/data axllent/mailpit:v1.34.0
```

`RUSTFS_ACCESS_KEY` i `RUSTFS_SECRET_KEY` moraju biti isti kao `S3_ACCESS_KEY` i `S3_SECRET_KEY` u `files-service/.env.docker`.

Cassandri je potrebno oko minut da se pokrene.

## 3. Servisi

Konfiguracija se ne nalazi u image-u, već se prosleđuje pri pokretanju preko `--env-file`. U svakom servisu se napravi lokalni fajl `.env.docker` na osnovu `.env.docker.example` i u njega se upišu pravi tajni ključevi. Fajl `.env.docker` se ne čuva u git-u. `INTERNAL_API_KEY` mora biti isti u Users i Files servisu.

```
docker build -t gdrive-users-service ./users-service
docker build -t gdrive-files-service ./files-service
docker build -t gdrive-notifications-service ./notifications-service
```

```
docker run -d --name users-service --network gdrive --env-file users-service/.env.docker -p 8001:8001 gdrive-users-service
docker run -d --name files-service --network gdrive --env-file files-service/.env.docker -p 8002:8002 gdrive-files-service
docker run -d --name notifications-service --network gdrive --env-file notifications-service/.env.docker -p 8003:8003 gdrive-notifications-service
```

## 4. API Gateway

Adrese servisa, dozvoljena adresa klijentske aplikacije (CORS) i ograničenje broja zahteva nisu zakucani u `gateway/nginx.conf`, već se zadaju promenljivama okruženja pri pokretanju. Podrazumevane adrese servisa su nazivi kontejnera u mreži `gdrive`:

| Promenljiva | Podrazumevana vrednost |
|---|---|
| `USERS_SERVICE_ADDRESS` | `users-service:8001` |
| `FILES_SERVICE_ADDRESS` | `files-service:8002` |
| `NOTIFICATIONS_SERVICE_ADDRESS` | `notifications-service:8003` |
| `CORS_ALLOWED_ORIGIN` | `http://localhost:5173` |
| `AUTH_RATE_LIMIT` | `10r/m` |
| `AUTH_RATE_LIMIT_BURST` | `5` |
| `API_RATE_LIMIT` | `300r/m` |
| `API_RATE_LIMIT_BURST` | `100` |
| `TLS_CERT_FILE` | `/etc/nginx/certs/gateway.crt` |
| `TLS_KEY_FILE` | `/etc/nginx/certs/gateway.key` |
| `TLS_CERT_HOST` | `localhost` |
| `TLS_CERT_DAYS` | `365` |

```
docker build -t gdrive-gateway ./gateway
docker run -d --name gateway --network gdrive -p 8000:443 -v gateway-certs:/etc/nginx/certs gdrive-gateway
```

Gateway periodično ponovo proverava adrese servisa, pa nije potrebno restartovati ga kada se kontejner servisa ponovo napravi.

Ako servisi rade lokalno (uvicorn), a ne u kontejnerima, adrese se zadaju pri pokretanju:

```
docker run -d --name gateway -p 8000:443 -v gateway-certs:/etc/nginx/certs -e USERS_SERVICE_ADDRESS=host.docker.internal:8001 -e FILES_SERVICE_ADDRESS=host.docker.internal:8002 -e NOTIFICATIONS_SERVICE_ADDRESS=host.docker.internal:8003 gdrive-gateway
```

## 5. Klijentska aplikacija

Image se pravi u dve faze: prvo se React aplikacija izgradi (`npm run build`), a zatim nginx služi gotove statičke fajlove. Adresa Gateway-a se zadaje pri izgradnji kao build parametar `VITE_API_URL` (podrazumevano `https://localhost:8000`).

```
docker build -t gdrive-frontend ./frontend
docker run -d --name frontend --network gdrive -p 5173:80 gdrive-frontend
```

Sa drugom adresom Gateway-a:

```
docker build --build-arg VITE_API_URL=https://localhost:8000 -t gdrive-frontend ./frontend
```

Aplikacija je dostupna na `http://localhost:5173` (ovu adresu Gateway dozvoljava u CORS podešavanju).

Ista vrednost `VITE_API_URL` upisuje se i u zaglavlje Content-Security-Policy (`connect-src`), pa aplikacija sme da šalje zahteve samo sopstvenoj adresi i Gateway-u (vidi `docs/zastita-od-xss-i-injection.md`).

## 6. Provera

```
docker ps
```

Servisi, Gateway i klijentska aplikacija imaju status `(healthy)`.

- Gateway: `https://localhost:8000/health`
- Klijentska aplikacija: `http://localhost:5173`
- Mailpit (pristigli imejlovi): `http://localhost:8025`
- RustFS konzola: `http://localhost:9001`

## Napomene

- Ako se kontejner baze ili servisa obriše i ponovo napravi, dobija novu IP adresu u mreži. Gateway to sam prepoznaje. Ako Notifications servis ne može da se poveže sa Cassandrom posle njenog ponovnog pravljenja, treba ga restartovati (`docker restart notifications-service`).
- Podaci se brišu samo brisanjem volume-a: `docker volume rm gdrive-mongo-data` (i ostali).
