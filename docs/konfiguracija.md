# Konfiguracija sistema

Adrese, portovi, vremenska ograničenja i lozinke nisu upisani u kod. Zadaju se kao promenljive okruženja, pa se sistem podešava bez izmene koda.

## Gde se nalazi

Svaki servis ima dva fajla: `.env` za lokalno pokretanje i `.env.docker` za Docker. Prave se kopiranjem fajlova `.env.example` i `.env.docker.example`, u kojima su navedeni svi parametri.

U korenu projekta je još jedan `.env`, sa pristupnim podacima za RustFS.

Podešavanja Gateway-a su u `gateway/Dockerfile`, a mogu se promeniti u `docker-compose.yml`.

Klijentska aplikacija ima samo `VITE_API_URL`, adresu Gateway-a. Ona se upisuje pri izgradnji aplikacije.

Pravi `.env` fajlovi se ne čuvaju u git-u, jer sadrže tajne podatke: `JWT_SECRET`, `INTERNAL_API_KEY` i pristupne podatke za RustFS.

## Provera pri pokretanju

Servis pri pokretanju proverava sve parametre. Ako neki nedostaje ili nije ispravan, servis se ne pokreće i ispisuje šta treba popraviti. Vrednosti tajnih podataka se ne ispisuju.

Na primer, `JWT_SECRET` mora imati najmanje 32 karaktera, a `INTERNAL_API_KEY` najmanje 16.

## Users servis

Ovde se podešavaju MongoDB, mail server i JWT token. Podešava se i koliko važe OTP kod, linkovi iz imejlova i lozinka, kolika je kvota korisnika i koliko zahteva korisnik može da pošalje u minuti.

Parametri koji se završavaju na `_MINUTES` su u minutima, a oni na `_BYTES` u bajtovima.

## Files servis

Ovde se podešavaju MongoDB, RustFS, adresa Users servisa, najveća veličina datoteke i dozvoljeni tipovi datoteka.

## Notifications servis

Ovde se podešavaju Cassandra i adresa Users servisa.

## API Gateway

Ovde se podešavaju adrese servisa, adresa klijentske aplikacije (`CORS_ALLOWED_ORIGIN`), ograničenje broja zahteva i sertifikati.

Prijava i resetovanje lozinke dozvoljavaju 10 zahteva u minuti sa jedne IP adrese, a ostale putanje 300.

## Sertifikati servisa

Putanje do sertifikata su `TLS_CERT_FILE`, `TLS_KEY_FILE` i `TLS_CA_FILE`. Zadate su u `Dockerfile`-u svakog servisa i ne treba ih menjati.

Zato u Docker-u `USERS_SERVICE_URL` mora da počinje sa `https://`. Pri lokalnom pokretanju nema sertifikata, pa počinje sa `http://`.

## Bezbednosni logovi

`SECURITY_LOG_FILE` je putanja do log-datoteke. Zadata je u `Dockerfile`-u svakog servisa. Pri lokalnom pokretanju nije zadata, pa se događaji samo ispisuju u terminalu.

## Šta mora da se poklapa

- `INTERNAL_API_KEY` mora biti isti u Users i Files servisu, inače otpremanje datoteka ne radi.
- `CORS_ALLOWED_ORIGIN` i `FRONTEND_URL` moraju biti adresa klijentske aplikacije.
- `VITE_API_URL` mora biti adresa Gateway-a i počinjati sa `https://`.
- Ako se poveća `MAX_UPLOAD_SIZE_BYTES`, treba povećati i `client_max_body_size` u `gateway/nginx.conf`.

## Kako se menja

U Docker-u treba izmeniti vrednost u `.env.docker` i pokrenuti `docker compose up -d`. Za klijentsku aplikaciju i Gateway `Dockerfile` treba dodati i `--build`.

Pri lokalnom pokretanju treba izmeniti `.env` i ponovo pokrenuti servis.
