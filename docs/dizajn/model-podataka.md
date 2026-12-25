# Model podataka

Svaki servis ima svoju bazu i ne pristupa bazama drugih servisa. Podatke drugog servisa dobija samo preko njegovog API-ja. Atributi svih entiteta su u `atributi.md`.

## Users servis (MongoDB)

- **User** – registrovani korisnik: lični podaci, heš lozinke, uloga i kvota.
- **RevokedToken** – poništeni tokeni posle odjave.
- **AuditLog** – bezbednosni događaji.
- **QuotaRequest** – zahtevi za povećanje kvote.
- **RateLimit** – brojač zahteva po korisniku.

Koristimo dokument-orijentisanu bazu jer se korisnik čita kao jedan dokument i lako mu se dodaju nova polja.

## Files servis (MongoDB i RustFS)

- **Item** – folder ili datoteka. Polje `type` govori šta je.
- **StorageSync** – korisnici kojima treba ponovo uskladiti zauzeće.
- **Sadržaj datoteke** – čuva se u RustFS-u, a u bazi je samo ključ do njega.

Folderi i datoteke su u istoj kolekciji, pa se sadržaj foldera dobija jednim upitom. Svaka stavka pamti roditelja i sve foldere iznad sebe, pa folderi mogu biti proizvoljno duboki.

## Notifications servis (Cassandra)

- **Notification** – jedno obaveštenje za korisnika.

Koristimo wide-column bazu jer obaveštenja ima mnogo, a uvek ih čitamo isto: za jednog korisnika, najnovija prva.

## Sharing servis (Neo4j) – planirano

- **User** – korisnik.
- **Group** – grupa korisnika.
- **Item** – podeljen folder ili datoteka.

Entiteti su povezani vezama: korisnik je vlasnik grupe, član grupe ili ima pristup stavci. Graf baza je dobra jer se pristup proverava kao putanja od korisnika do stavke.

## Analytics servis (MongoDB) – planirano

- **ActivityEvent** – jedna aktivnost korisnika. Događaji se samo dodaju, ne menjaju se.
- **UserAnalytics** – izračunata analitika korisnika.
- **FileAccessStats** – broj pristupa po datoteci.

## Veze između servisa

Item pamti `owner_id`, a to je ID korisnika iz Users servisa. Isto važi za `user_id` u obaveštenjima. Pošto su baze odvojene, između njih nema stranih ključeva.
