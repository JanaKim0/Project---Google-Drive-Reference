# REST API

Klijentska aplikacija šalje zahteve samo API Gateway-u, na adresu `https://localhost:8000`. Gateway ih prosleđuje servisima: `/api/users` Users servisu, `/api/files` Files servisu i `/api/notifications` Notifications servisu.

Zahtevi i odgovori su u JSON formatu. Jedino se datoteke šalju kao `multipart/form-data`.

## Prijava

Posle prijave korisnik dobija JWT token, koji važi 60 minuta. Šalje se u zaglavlju:

```
Authorization: Bearer <token>
```

Posle odjave token više ne važi.

## Greške

Svaka greška ima polje `detail` sa porukom. Kada podaci nisu ispravni, postoji i polje `errors` sa porukom za svako polje.

- 400 – zahtev ne može da se izvrši, na primer link je istekao
- 401 – korisnik nije prijavljen ili je token istekao
- 403 – korisnik nema dozvolu
- 404 – ne postoji ili pripada drugom korisniku
- 405 – metoda nije dozvoljena
- 409 – već postoji ili je u međuvremenu izmenjeno
- 413 – datoteka je prevelika
- 415 – tip datoteke nije dozvoljen
- 422 – podaci nisu ispravni
- 429 – previše zahteva
- 503 – servis trenutno nije dostupan
- 507 – nema dovoljno prostora

## Users servis

Bez prijave:

- `POST /api/users/register` – registracija, šalje imejl sa linkom za potvrdu
- `POST /api/users/verify` – potvrda naloga
- `POST /api/users/login` – provera lozinke, šalje kod na imejl
- `POST /api/users/login/verify` – provera koda, vraća token
- `POST /api/users/login/magic-link/request` – šalje link za prijavu
- `POST /api/users/login/magic-link/verify` – prijava preko linka, vraća token
- `POST /api/users/password-reset/request` – šalje link za novu lozinku
- `POST /api/users/password-reset/confirm` – postavlja novu lozinku

Uz prijavu:

- `POST /api/users/logout` – odjava
- `GET /api/users/users/me` – podaci o korisniku
- `POST /api/users/users/me/password` – promena lozinke
- `GET /api/users/users/me/quota` – kvota i zauzeće
- `GET /api/users/users/me/quota-requests` – zahtevi korisnika za veću kvotu
- `POST /api/users/users/me/quota-requests` – novi zahtev za veću kvotu

Samo administrator:

- `GET /api/users/admin/users` – svi korisnici
- `GET /api/users/admin/quota-requests` – svi zahtevi za kvotu
- `POST /api/users/admin/quota-requests/{id}/approve` – odobravanje zahteva
- `POST /api/users/admin/quota-requests/{id}/reject` – odbijanje zahteva

Kod za prijavu važi 5 minuta i može se pogrešiti najviše 5 puta. Link za prijavu i link za novu lozinku važe 15 minuta i mogu se iskoristiti jednom.

Kada neko traži link, odgovor je uvek isti. Tako se ne otkriva da li nalog sa tim imejlom postoji.

## Files servis

Svi endpointi traže prijavu. Umesto ID-ja foldera može da se koristi `root`, što je početni folder.

- `POST /api/files/folders` – novi folder
- `GET /api/files/folders/{folder_id}/content` – sadržaj foldera
- `GET /api/files/folders/{folder_id}/path` – putanja do foldera
- `POST /api/files/folders/{folder_id}/files` – otpremanje datoteke
- `POST /api/files/files/{file_id}/versions` – nova verzija datoteke
- `PATCH /api/files/items/{item_id}` – promena naziva
- `GET /api/files/files/{file_id}/integrity` – provera da li je datoteka izmenjena
- `GET /api/files/allowed-types` – dozvoljeni tipovi datoteka

Korisnik vidi samo svoje foldere i datoteke. Za tuđe dobija 404, kao da ne postoje.

Najveća datoteka je 100 MB. Dozvoljeni su samo tipovi sa spiska u konfiguraciji. Ne verujemo samo ekstenziji, već proveravamo i početak sadržaja (magic bytes). Zato se `.exe` preimenovan u `.pdf` odbija. Ekstenzija se ne može promeniti ni preimenovanjem.

Za svaku datoteku čuvamo SHA-256 sadržaja. Klijent ga računa pre slanja, a server posle prijema. Ako se razlikuju, datoteka je oštećena u prenosu i odbija se. Kasnije se na isti način proverava da li je sačuvana datoteka izmenjena.

## Notifications servis

- `GET /api/notifications/notifications` – obaveštenja prijavljenog korisnika, najnovija su prva

## Pravila za unos

Pravila se proveravaju na serveru, a iste poruke prikazuje i klijent.

- Ime i prezime: 2–50 slova, dozvoljeni su i razmak, crtica i apostrof.
- Imejl: ispravan format, najviše 254 znaka.
- Nova lozinka: 8–64 znaka, bar jedno veliko slovo, malo slovo, cifra i specijalni znak.
- Kod za prijavu: tačno 6 cifara.
- Naziv foldera i datoteke: najviše 255 znakova, bez kosih crta i nevidljivih znakova.
- Željena kvota: ceo broj, veći od trenutne kvote, najviše 10 GB.

Nevidljivi znakovi su zabranjeni, jer se njima naziv može lažno prikazati. Na primer, `.exe` može da izgleda kao `.pdf`.

## Ograničenje broja zahteva

Prijava i resetovanje lozinke dozvoljavaju 10 zahteva u minuti sa jedne IP adrese. To štiti od pogađanja lozinke. Za ostale putanje ograničenje je 300 zahteva u minuti po IP adresi i 120 po korisniku.

## Kontrola pristupa

Korisnik se uvek uzima iz tokena, pa ne može da traži tuđe podatke. Uloga administratora se čita iz baze pri svakom zahtevu.

Files i Notifications servis proveravaju token kod Users servisa. Ako Users ne radi, zahtev se odbija.

Interni endpointi (`/internal/...`) služe samo za komunikaciju između servisa. Gateway ih ne propušta, a servis traži i poseban ključ.

Zahtevi iz pregledača su dozvoljeni samo sa adrese klijentske aplikacije (CORS).
