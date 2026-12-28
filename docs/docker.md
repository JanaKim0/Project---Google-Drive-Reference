# Pokretanje sistema u Docker-u

Svaki deo sistema radi u svom kontejneru. Svi se pokreću zajedno, pomoću fajla `docker-compose.yml`. Komande se pokreću iz korenskog foldera projekta.

## Priprema

U korenu projekta treba napraviti fajl `.env` na osnovu `.env.example` i upisati pristupne podatke za RustFS.

U svakom servisu treba napraviti fajl `.env.docker` na osnovu `.env.docker.example` i upisati svoje tajne ključeve. `INTERNAL_API_KEY` mora biti isti u Users i Files servisu.

Ovi fajlovi se ne čuvaju u git-u.

## Pokretanje

```
docker compose up -d --build
```

Prvo se prave sertifikati i pokreću baze, zatim servisi, pa Gateway i na kraju klijentska aplikacija. Prvo pokretanje traje nekoliko minuta, jer se najduže čeka Cassandra.

Stanje se proverava komandom `docker compose ps`. Svi kontejneri treba da budu `healthy`. Kontejner `certs` se ne vidi na spisku, jer se ugasi čim napravi sertifikate.

Pre prvog korišćenja treba otvoriti `https://localhost:8000/health` i prihvatiti upozorenje o sertifikatu. Bez toga pregledač blokira zahteve aplikacije.

Aplikacija je na adresi `http://localhost:5173`, a imejlovi koje sistem šalje vide se na `http://localhost:8025`. RustFS konzola je na `http://localhost:9001`.

Users, Files i Notifications servis koriste portove 8001, 8002 i 8003, ali se ne mogu otvoriti u pregledaču. Njima se pristupa samo preko Gateway-a.

## Zaustavljanje

```
docker compose down
```

Podaci ostaju sačuvani. Ako treba obrisati i podatke, koristi se `docker compose down -v`.

## Greške

Ako servis ne radi, razlog se vidi u logovima:

```
docker compose logs users-service
```

Ako je obrisan i ponovo napravljen samo kontejner Cassandre, treba restartovati i Notifications servis: `docker compose restart notifications-service`.

## Administrator

Registracija uvek pravi običnog korisnika. Da bi neko postao administrator, prvo treba da se registruje i potvrdi nalog, a zatim se pokreće:

```
docker compose exec users-service python -m app.make_admin <imejl>
```

## Test notifikacije

```
docker compose exec notifications-service python -m app.seed <id_korisnika>
```
