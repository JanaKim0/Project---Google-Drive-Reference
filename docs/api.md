# REST API – dokumentacija

Klijentska aplikacija komunicira sa sistemom isključivo preko **API Gateway-a**.

- **Osnovna adresa:** `https://localhost:8000` (samo HTTPS; zahtev preko `http://` se preusmerava na `https://`, vidi `docs/zastita-podataka-u-prenosu.md`)
- **Prefiksi:** `/api/users/...` → Users servis, `/api/files/...` → Files servis, `/api/notifications/...` → Notifications servis. Gateway uklanja prefiks pre prosleđivanja.
- **Format:** zahtevi i odgovori su JSON (`Content-Type: application/json`), osim otpremanja datoteka (`multipart/form-data`).

## 1. Opšta pravila

### 1.1 Autentifikacija

Endpointi označeni sa **Prijava: da** zahtevaju JWT token dobijen na `POST /api/users/login/verify`:

```
Authorization: Bearer <access_token>
```

Token važi 60 minuta (`JWT_EXPIRE_MINUTES`). Posle odjave token se poništava.

### 1.2 Format grešaka

Svaka greška ima polje `detail` sa porukom za korisnika:

```json
{ "detail": "Niste prijavljeni ili je sesija istekla." }
```

Greška validacije (422) dodatno sadrži poruke po poljima:

```json
{
  "detail": "Podaci nisu ispravni.",
  "errors": { "email": "Imejl nije u ispravnom formatu." }
}
```

### 1.3 Zajednički odgovori

| Status | Kada | Poruka |
|---|---|---|
| 401 | Token nedostaje, nije ispravan, istekao je ili je poništen | Niste prijavljeni ili je sesija istekla. |
| 403 | Administratorski endpoint, a korisnik nema ulogu `admin` | Nemate dozvolu za ovu akciju. |
| 404 | Putanja ne postoji na Gateway-u | Putanja ne postoji. |
| 405 | Metoda koju Gateway ne prihvata (dozvoljene su samo `GET`, `HEAD`, `POST`, `PATCH` i `OPTIONS`) | Metoda nije dozvoljena. |
| 422 | Neispravno telo zahteva ili parametri | Podaci nisu ispravni. (+ `errors`) |
| 429 | Prekoračeno ograničenje broja zahteva (vidi 5.2); uz odgovor servisa ide zaglavlje `Retry-After` | Previše zahteva. Pokušajte ponovo za minut. |
| 503 | Files/Notifications servis ne može da proveri token kod Users servisa | Servis za korisnike trenutno nije dostupan. Pokušajte kasnije. |

Svi odgovori Gateway-a imaju zaglavlje `Cache-Control: no-store`, pa pregledač ne čuva tokene, lične podatke ni sadržaj datoteka u kešu. Osetljivi podaci se nikada ne šalju u URL-u (vidi `docs/zastita-podataka-u-prenosu.md`).


### 1.4 Validacija ulaznih podataka

Svi ulazni podaci proveravaju se na serveru (Pydantic šeme, `extra="forbid"` – nepoznata polja se odbijaju). Ista pravila, sa istim porukama, proveravaju se i na klijentu pre slanja (`frontend/src/utils/validation.js`), ali je provera na serveru uvek merodavna.

| Polje | Dozvoljeno (whitelist) | Dužina / opseg |
|---|---|---|
| Ime, prezime | slova (uključujući č, ć, ž, š, đ), razmak, `'`, `-` | 2–50 posle uklanjanja razmaka; na ulazu najviše 100 |
| Imejl | lokalni deo `A–Z a–z 0–9 . _ % + -` (bez tačke na početku, na kraju i dve uzastopne); domen od delova `A–Z a–z 0–9 -` odvojenih tačkom, završava se sa najmanje 2 slova | najviše 254 (lokalni deo 64); na ulazu najviše 320 |
| Nova lozinka | bilo koji vidljivi znakovi; zabranjeni kontrolni i nevidljivi znakovi; obavezno veliko i malo slovo, cifra i specijalni karakter | 8–64 karaktera i najviše 72 bajta; na ulazu najviše 128 |
| OTP kod | tačno 6 cifara | na ulazu najviše 10 |
| Token iz linka | – | 1–128 |
| Naziv foldera, datoteke, novi naziv | slova bilo kog pisma, cifre, dijakritički znaci, razmak, crtice, simboli valuta i emodžiji (jedan znak) i `. , - _ ( ) [ ] { } ' ! & + = # @ % ~ ; ^ $`; ne sme se sastojati samo od tačaka | 1–255 posle normalizacije; na ulazu najviše 1000 |
| Željena kvota | striktno ceo broj (odbija se `true`, `1.5`, `"5"`) | 1 B – najveća kvota iz konfiguracije |
| `limit`, `offset`, `sort`, `order` | celi brojevi / vrednost iz fiksnog skupa | `limit` 1–100 (Files 1–200), `offset` 0–100 000 |
| Identifikatori u putanji | MongoDB ObjectId | najviše 24 karaktera |

Dodatno:

- **Provera dužine pre obrade** (boundary checking): najveća dužina zadaje se u šemi, pa se predugačak tekst odbija pre uklanjanja razmaka i provere regularnim izrazom.
- **Unicode normalizacija (NFC)** za nazive foldera i datoteka: isto slovo zapisano jednim ili sa dva znaka (npr. „č“ i „c“ + „ˇ“) smatra se istim nazivom.
- **Nevidljivi i kontrolni znakovi** (nulti bajt, novi red, znakovi za promenu smera teksta kao U+202E, zero-width znakovi, meka crtica) nisu dozvoljeni u nazivima i novim lozinkama – sprečava se lažno prikazivanje naziva (npr. `…exe` koji izgleda kao `.pdf`).
- **Injection:** vrednosti iz zahteva u MongoDB upite ulaze kao tipizovani podaci (tekst ili ceo broj), pa se operator poput `{"$ne": ""}` ne može podmetnuti umesto vrednosti; Cassandra upiti koriste pripremljene izraze (prepared statements).
- **Logovi:** u log se upisuju samo identifikatori iz baze, HTTP statusi i greške sistema, a ne tekst koji unosi korisnik, pa nije moguće podmetnuti lažne redove u log (log injection).

## 2. Users servis – `/api/users`

| Metoda | Putanja | Prijava | Opis |
|---|---|---|---|
| POST | `/api/users/register` | ne | Registracija |
| POST | `/api/users/verify` | ne | Potvrda naloga (link iz imejla) |
| POST | `/api/users/login` | ne | Prvi korak prijave – slanje OTP koda |
| POST | `/api/users/login/verify` | ne | Drugi korak prijave – provera OTP koda |
| POST | `/api/users/login/magic-link/request` | ne | Zahtev za magični link za prijavu |
| POST | `/api/users/login/magic-link/verify` | ne | Prijava putem magičnog linka |
| POST | `/api/users/logout` | da | Odjava |
| GET | `/api/users/users/me` | da | Podaci o prijavljenom korisniku |
| GET | `/api/users/users/me/quota` | da | Kvota skladišta |
| POST | `/api/users/users/me/quota-requests` | da | Zahtev za povećanje kvote |
| GET | `/api/users/users/me/quota-requests` | da | Sopstveni zahtevi za povećanje kvote |
| POST | `/api/users/users/me/password` | da | Promena lozinke |
| POST | `/api/users/password-reset/request` | ne | Zahtev za resetovanje lozinke |
| POST | `/api/users/password-reset/confirm` | ne | Postavljanje nove lozinke |
| GET | `/api/users/admin/users` | admin | Svi korisnici sa kvotom i zauzećem |
| GET | `/api/users/admin/quota-requests` | admin | Svi zahtevi za povećanje kvote |
| POST | `/api/users/admin/quota-requests/{id}/approve` | admin | Odobravanje zahteva za kvotu |
| POST | `/api/users/admin/quota-requests/{id}/reject` | admin | Odbijanje zahteva za kvotu |

### POST /api/users/register

Telo:
```json
{
  "first_name": "Ana",
  "last_name": "Anić",
  "email": "ana@example.com",
  "password": "Lozinka1!",
  "confirm_password": "Lozinka1!"
}
```
Pravila: ime i prezime 2–50 slova; lozinka 8–64 karaktera, mora sadržati veliko slovo, malo slovo, cifru i specijalni karakter.

| Status | Odgovor |
|---|---|
| 201 | `{ "id", "first_name", "last_name", "email" }` – poslat je imejl sa linkom za potvrdu |
| 409 | Imejl je već registrovan. |
| 422 | Greške po poljima |

### POST /api/users/verify

Telo: `{ "token": "<token iz linka>" }`

| Status | Odgovor |
|---|---|
| 200 | `{ "message": "Nalog je uspešno potvrđen." }` |
| 400 | Link za potvrdu nije ispravan ili je već iskorišćen. / Link za potvrdu je istekao. |

### POST /api/users/login

Telo: `{ "email": "...", "password": "..." }`

| Status | Odgovor |
|---|---|
| 200 | `{ "message": "Kod za prijavu je poslat na imejl." }` – OTP kod važi 5 minuta |
| 401 | Pogrešan imejl ili lozinka. |
| 403 | Nalog nije potvrđen. Proverite svoj imejl. |
| 403 | Lozinka je istekla – telo sadrži i `"code": "PASSWORD_EXPIRED"` |
| 503 | Slanje koda nije uspelo. Pokušajte ponovo. |
| 429 | Ograničenje broja zahteva (Gateway) |

### POST /api/users/login/verify

Telo: `{ "email": "...", "otp": "123456" }`

| Status | Odgovor |
|---|---|
| 200 | `{ "access_token": "...", "token_type": "bearer", "expires_in": 3600 }` |
| 401 | Kod nije ispravan. Preostalo pokušaja: N. / Kod nije ispravan ili je istekao. Prijavite se ponovo. |
| 429 | Previše pogrešnih pokušaja (najviše 5) ili ograničenje broja zahteva na Gateway-u |

### POST /api/users/login/magic-link/request

Telo: `{ "email": "..." }`

**200** uvek isti odgovor: „Ako potvrđen nalog sa ovim imejlom postoji, poslali smo link za prijavu.“ – ne otkriva se da li nalog postoji. Novi link najranije posle 1 minuta; link važi 15 minuta i može se iskoristiti samo jednom.

### POST /api/users/login/magic-link/verify

Telo: `{ "token": "..." }` (token iz linka u imejlu)

| Status | Odgovor |
|---|---|
| 200 | `{ "access_token": "...", "token_type": "bearer", "expires_in": 3600 }` – bez OTP koda, jer link stiže na imejl korisnika |
| 401 | Link za prijavu nije ispravan, istekao je ili je već iskorišćen. Zatražite novi. |
| 403 | Lozinka je istekla – `{ "detail": "...", "code": "PASSWORD_EXPIRED" }`, prijava je onemogućena i putem magičnog linka |
| 429 | Ograničenje broja zahteva na Gateway-u |


### POST /api/users/logout

Bez tela. **200** `{ "message": "Uspešno ste se odjavili." }`

### GET /api/users/users/me

**200**
```json
{
  "id": "...", "first_name": "...", "last_name": "...", "email": "...",
  "role": "user",
  "password_expires_at": "2026-12-31T10:00:00Z",
  "password_expiry_warning": false
}
```

### GET /api/users/users/me/quota

**200** `{ "quota_bytes": 1073741824, "used_bytes": 0, "available_bytes": 1073741824 }`


### POST /api/users/users/me/quota-requests

Telo: `{ "requested_quota_bytes": 5368709120 }`

| Status | Odgovor |
|---|---|
| 201 | `{ "id", "current_quota_bytes", "requested_quota_bytes", "status": "PENDING", "created_at", "resolved_at": null }` |
| 400 | Željena kvota mora biti veća od trenutne / Najveća kvota koja se može zatražiti je N GB. |
| 409 | Već imate zahtev za povećanje kvote koji čeka na odobrenje. |
| 422 | Greške po poljima (vrednost nije ceo broj, nedozvoljeno polje) |

Korisnik može imati najviše jedan zahtev sa statusom `PENDING`; to obezbeđuje i jedinstveni indeks u bazi.

### GET /api/users/users/me/quota-requests

**200** `{ "max_quota_bytes": 10737418240, "requests": [ ... ] }` – poslednjih 20 zahteva prijavljenog korisnika, najnoviji prvi. Status je `PENDING`, `APPROVED` ili `REJECTED`.

### POST /api/users/users/me/password

Telo: `{ "current_password", "new_password", "confirm_new_password" }`

| Status | Odgovor |
|---|---|
| 200 | Lozinka je uspešno promenjena. Prijavite se ponovo. |
| 400 | Trenutna lozinka nije ispravna. / Lozinka mora biti stara najmanje jedan dan… |
| 422 | Greške po poljima (jačina lozinke, poklapanje, nova ≠ trenutna) |

### POST /api/users/password-reset/request

Telo: `{ "email": "..." }`

**200** uvek isti odgovor: „Ako nalog sa ovim imejlom postoji, poslali smo link…“ – ne otkriva se da li nalog postoji. Novi link najranije posle 1 minuta; link važi 15 minuta.

### POST /api/users/password-reset/confirm

Telo: `{ "token", "new_password", "confirm_new_password" }`

| Status | Odgovor |
|---|---|
| 200 | Lozinka je uspešno resetovana. Prijavite se sa novom lozinkom. |
| 400 | Link nije ispravan ili je iskorišćen / istekao je / lozinka mlađa od jednog dana / nova lozinka ista kao trenutna |
| 422 | Greške po poljima |

### GET /api/users/admin/users

Samo za korisnika sa ulogom `admin`; uloga se proverava u bazi pri svakom zahtevu. Parametri: `limit` (1–100, podrazumevano 20), `offset` (≥ 0). Ukupan broj korisnika je u zaglavlju `X-Total-Count`.

**200** `[ { "id", "first_name", "last_name", "email", "role", "is_verified", "created_at", "quota_bytes", "used_bytes", "available_bytes" } ]` – najnoviji prvi. Heš lozinke, tokeni i OTP se ne vraćaju.

### GET /api/users/admin/quota-requests

Samo za administratora. Parametri: `status` (`PENDING`, `APPROVED`, `REJECTED` ili bez filtera), `limit`, `offset`; ukupan broj je u `X-Total-Count`.

**200** `[ { "id", "user_id", "user_email", "user_first_name", "user_last_name", "current_quota_bytes", "requested_quota_bytes", "status", "created_at", "resolved_at", "resolved_by_email" } ]` – najnoviji prvi.

Svaki pregled se beleži u audit log (`ADMIN_VIEWED_USERS`, `ADMIN_VIEWED_QUOTA_REQUESTS`).

### POST /api/users/admin/quota-requests/{id}/approve i /reject

Samo za administratora, bez tela. Rešiti se može samo zahtev sa statusom `PENDING`; status se menja atomski, pa se isti zahtev ne može rešiti dva puta. Pri odobravanju se kvota korisnika postavlja na traženu vrednost, uz ponovnu proveru da nije veća od `MAX_STORAGE_QUOTA_BYTES`.

| Status | Odgovor |
|---|---|
| 200 | Rešen zahtev (isti format kao u listi), sa `status`, `resolved_at` i `resolved_by_email` |
| 400 | Neispravan identifikator zahteva. / Najveća kvota koja se može zatražiti je N GB. |
| 403 | Nemate dozvolu za ovu akciju. |
| 404 | Zahtev nije pronađen. / Korisnik nije pronađen. |
| 409 | Zahtev je već rešen. |

Odluka se beleži u audit log korisnika (`QUOTA_REQUEST_APPROVED` / `QUOTA_REQUEST_REJECTED`, sa `admin_id` i `request_id`), a korisnik dobija obaveštenje na imejl.

## 3. Files servis – `/api/files`

Svi endpointi zahtevaju prijavu. Umesto ID-ja foldera može se koristiti `root` (Moj disk).
Korisnik vidi samo svoje stavke – tuđa ili nepostojeća stavka daje **404** (ne otkriva se da postoji).

| Metoda | Putanja | Opis |
|---|---|---|
| POST | `/api/files/folders` | Kreiranje foldera |
| GET | `/api/files/folders/{folder_id}/content` | Sadržaj foldera |
| GET | `/api/files/folders/{folder_id}/path` | Putanja do foldera (breadcrumbs) |
| POST | `/api/files/folders/{folder_id}/files` | Otpremanje datoteke |
| POST | `/api/files/files/{file_id}/versions` | Nova verzija datoteke |
| PATCH | `/api/files/items/{item_id}` | Preimenovanje foldera ili datoteke |
| GET | `/api/files/allowed-types` | Dozvoljeni tipovi datoteka |
| GET | `/api/files/files/{file_id}/integrity` | Provera integriteta sačuvane datoteke |

### POST /api/files/folders

Telo: `{ "name": "Dokumenti", "parent_id": null }` – `parent_id: null` znači Moj disk. Naziv do 255 karaktera, samo dozvoljeni znakovi (vidi 1.4).

| Status | Odgovor |
|---|---|
| 201 | `{ "id", "name", "parent_id", "created_at" }` |
| 404 | Folder nije pronađen. (roditelj) |
| 409 | Folder sa ovim nazivom već postoji na ovoj lokaciji. |

### GET /api/files/folders/{folder_id}/content

Parametri: `sort` = `name` \| `size` \| `updated_at` (podrazumevano `name`), `order` = `asc` \| `desc`, `limit` 1–200 (podrazumevano 50), `offset` ≥ 0. Folderi su uvek pre datoteka.

**200** – niz stavki; zaglavlje `X-Total-Count` sadrži ukupan broj stavki:
```json
[{ "id": "...", "name": "plan.pdf", "type": "file", "size": 1024,
   "content_type": "application/pdf", "sha256": "9f86d0…", "created_at": "...", "updated_at": "..." }]
```
**404** Folder nije pronađen.

### GET /api/files/folders/{folder_id}/path

**200** `[{ "id": "...", "name": "Dokumenti" }, ...]` – od najvišeg foldera do traženog; za `root` prazan niz. **404** Folder nije pronađen.

### POST /api/files/folders/{folder_id}/files

`multipart/form-data`, polje `file`. Najveća veličina 100 MB. Dozvoljeni su samo tipovi iz `ALLOWED_FILE_EXTENSIONS`, a sadržaj mora odgovarati tipu (vidi 3.1). `content_type` određuje server prema tipu. Opciono polje `sha256` – SHA-256 sadržaja koji je izračunao klijent (64 heksadecimalna znaka); vidi 3.2.

| Status | Odgovor |
|---|---|
| 201 | `{ "id", "name", "parent_id", "size", "content_type", "version": 1, "sha256", "created_at", "updated_at" }` |
| 400 | Sadržaj datoteke je izmenjen ili oštećen tokom prenosa. Pokušajte ponovo. |
| 404 | Folder nije pronađen. |
| 409 | Datoteka sa ovim nazivom već postoji u ovom folderu. |
| 413 | Datoteka je prevelika. Maksimalna veličina je 100 MB. |
| 415 | Tip datoteke nije dozvoljen. Dozvoljeni tipovi: … / Sadržaj datoteke ne odgovara tipu .jpg. |
| 422 | Neispravan naziv datoteke (`errors.file`) ili format kontrolne sume (`errors.sha256`) |
| 503 | Skladište ili Users servis trenutno nije dostupan |
| 507 | Nemate dovoljno slobodnog prostora za ovu datoteku. |

### POST /api/files/files/{file_id}/versions

`multipart/form-data`, polje `file`. Naziv datoteke ostaje isti, `version` se povećava za 1. Nova verzija mora biti istog tipa kao postojeća datoteka (provera sadržaja prema ekstenziji postojeće datoteke). Polje `sha256` kao kod otpremanja; nova verzija dobija novu kontrolnu sumu.

| Status | Odgovor |
|---|---|
| 200 | Ažurirana datoteka (isti oblik kao kod otpremanja) |
| 404 | Datoteka nije pronađena. |
| 409 | Datoteka je u međuvremenu izmenjena. Pokušajte ponovo. |
| 400 / 413 / 415 / 422 / 503 / 507 | Kao kod otpremanja |

### PATCH /api/files/items/{item_id}

Telo: `{ "name": "Novi naziv" }`

| Status | Odgovor |
|---|---|
| 200 | Stavka (isti oblik kao u sadržaju foldera) |
| 400 | Ekstenzija datoteke se ne može menjati. |
| 404 | Stavka nije pronađena. |
| 409 | Stavka sa ovim nazivom već postoji na ovoj lokaciji. |

### GET /api/files/allowed-types

**200** `{ "extensions": ["7z", "bmp", "csv", …] }` – tipovi iz `ALLOWED_FILE_EXTENSIONS`; klijent ih koristi za izbor datoteke i proveru pre slanja.

### GET /api/files/files/{file_id}/integrity

Ponovo čita sadržaj datoteke iz object store-a, računa SHA-256 i upoređuje ga sa sačuvanom kontrolnom sumom.

| Status | Odgovor |
|---|---|
| 200 | `{ "status": "INTACT" \| "MODIFIED" \| "UNKNOWN", "sha256", "checked_at" }` |
| 404 | Datoteka nije pronađena. |
| 409 | Datoteka je u međuvremenu izmenjena. Pokušajte ponovo. (nova verzija otpremljena tokom provere) |
| 503 | Skladište datoteka trenutno nije dostupno. Pokušajte kasnije. |

- `INTACT` – sadržaj je isti kao pri otpremanju.
- `MODIFIED` – sadržaj se razlikuje ili objekat ne postoji u object store-u; u log se upisuje greška sa ID-jem datoteke i vlasnika.
- `UNKNOWN` – datoteka je otpremljena pre uvođenja kontrolnih suma (`sha256` je `null`).

### 3.1 Provera prava i tipa datoteke

**Pravo upisa.** Otpremanje, nova verzija, kreiranje podfoldera i preimenovanje prolaze kroz jednu zajedničku proveru prava upisa (`_can_write` u `files-service/app/routes.py`). Trenutno upis sme samo vlasnik; kada bude uvedeno deljenje, pravo izmene dodaje se samo na tom mestu. Tuđa stavka vraća 404, kao da ne postoji.

**Whitelist tipova.** Dozvoljeni tipovi zadaju se u `ALLOWED_FILE_EXTENSIONS` (konfiguracija Files servisa) i moraju biti iz tabele podržanih tipova (`files-service/app/file_types.py`); u suprotnom se servis ne pokreće. Namerno nisu podržani `html`, `htm`, `svg`, `js`, `exe`, `bat`, `sh` i slični tipovi, jer sadrže kod koji pregledač ili operativni sistem može da izvrši.

**Provera sadržaja (magic bytes).** Ekstenziji se ne veruje – početni bajtovi datoteke upoređuju se sa potpisom formata:

| Tip | Provera |
|---|---|
| pdf | počinje sa `%PDF-` |
| png, jpg/jpeg, gif, webp, bmp | `89 50 4E 47…`, `FF D8 FF`, `GIF87a`/`GIF89a`, `RIFF…WEBP`, `BM` |
| docx, xlsx, pptx | ZIP arhiva koja sadrži `[Content_Types].xml` i folder `word/`, `xl/` ili `ppt/` |
| odt, ods, odp | ZIP arhiva čiji fajl `mimetype` odgovara tipu |
| doc, xls, ppt | stari Office format `D0 CF 11 E0 A1 B1 1A E1` |
| zip, 7z, rtf | `PK 03 04` (ili prazna arhiva `PK 05 06`), `37 7A BC AF 27 1C`, `{\rtf` |
| mp3, wav, mp4 | `ID3` ili MPEG okvir, `RIFF…WAVE`, `ftyp` od 4. bajta |
| txt, csv, md | ispravan UTF-8 bez nultog bajta (tekst nema potpis) |

Provera se radi pre rezervisanja prostora i pre upisa u object store, pa odbijena datoteka ne menja zauzeće. `content_type` se uzima iz tabele, a ne pogađa iz naziva.

**Nova verzija i preimenovanje.** Nova verzija mora imati sadržaj istog tipa kao postojeća datoteka. Preimenovanjem se ne može promeniti ekstenzija datoteke, pa se provera tipa ne može zaobići.

**Log.** Svaki odbijen pokušaj upisuje se u log sa ID-jem korisnika i razlogom (`nedozvoljen tip`, `sadržaj ne odgovara tipu`), bez naziva datoteke.

### 3.2 Integritet datoteka

**Kontrolna suma pri otpremanju.** Pri otpremanju i novoj verziji server računa SHA-256 sadržaja (čitanje u delovima od 1 MB) i čuva ga u polju `sha256` dokumenta datoteke. Suma se vraća u odgovorima i u sadržaju foldera, a na klijentu se prikazuje kao opis (tooltip) naziva datoteke.

**Provera tokom prenosa.** Klijent pre slanja računa SHA-256 pomoću Web Crypto API-ja (`crypto.subtle.digest`) i šalje ga u polju `sha256`. Ako se razlikuje od sume koju je izračunao server, otpremanje se odbija (400), pre rezervisanja prostora i upisa u object store, a u log se upisuje ID korisnika i razlog. Polje nije obavezno – i bez njega server računa i čuva sumu.

**Provera sačuvanog sadržaja.** `GET /files/{file_id}/integrity` (dugme „Proveri integritet“) ponovo čita objekat iz object store-a i upoređuje sumu, pa se otkriva svaka naknadna izmena ili oštećenje sadržaja mimo aplikacije. Pravo provere prolazi kroz zajedničku proveru prava čitanja (`_can_read`).

**Zašto SHA-256.** Kriptografska heš funkcija bez poznatih kolizija: nije praktično napraviti drugi sadržaj sa istom sumom, pa se izmena ne može prikriti. MD5 i SHA-1 se ne koriste jer za njih postoje kolizije.

## 4. Notifications servis – `/api/notifications`

### GET /api/notifications/notifications

Prijava: da. Parametar `limit` 1–100 (podrazumevano 50). Najnovije notifikacije su prve.

| Status | Odgovor |
|---|---|
| 200 | `[{ "id", "type", "message", "is_read", "created_at" }]` |
| 503 | Servis za notifikacije trenutno nije dostupan. Pokušajte kasnije. |

## 5. Zaštita na Gateway-u

### 5.1 Endpointi koji nisu javni

Interni endpointi služe samo za komunikaciju između servisa i **nisu dostupni preko Gateway-a** – svaki zahtev na `/api/<servis>/internal/...` dobija **404**:

| Endpoint (Users servis) | Ko ga poziva | Zaštita |
|---|---|---|
| `POST /internal/users/{user_id}/storage/reserve` | Files servis pre otpremanja | `X-Internal-Api-Key` |
| `POST /internal/users/{user_id}/storage/release` | Files servis (kompenzacija, manja verzija) | `X-Internal-Api-Key` |

Files servis ih poziva direktno na adresi Users servisa, ne preko Gateway-a. Detalji: `docs/dizajn/komunikacija.md`.

### 5.2 Ograničenje broja zahteva

Za endpointe osetljive na pogađanje lozinke i koda važi ograničenje po IP adresi: **10 zahteva u minuti, uz kratkotrajni višak od 5 zahteva**. Ograničenje je zajedničko za sve navedene endpointe.

- `POST /api/users/login`
- `POST /api/users/login/verify`
- `POST /api/users/login/magic-link/request`
- `POST /api/users/login/magic-link/verify`
- `POST /api/users/password-reset/request`
- `POST /api/users/password-reset/confirm`

Posle prekoračenja Gateway odgovara **429** bez prosleđivanja servisu.

Pored toga važe još dva ograničenja:

| Ograničenje | Gde se proverava | Podrazumevano | Odgovor |
|---|---|---|---|
| Po IP adresi, za sve ostale `/api/...` putanje (i zahteve bez tokena) | Gateway (`API_RATE_LIMIT`, `API_RATE_LIMIT_BURST`) | 300 zahteva u minuti, uz višak od 100 | 429 |
| Po korisniku, za sve endpointe koji zahtevaju prijavu, u sva tri servisa | Users servis, pri proveri tokena (`USER_RATE_LIMIT_REQUESTS`, `USER_RATE_LIMIT_WINDOW_SECONDS`) | 120 zahteva u 60 sekundi | 429 + `Retry-After` |

Ograničenje po korisniku je zajedničko za ceo sistem: Files i Notifications servis svaki token proveravaju preko Users servisa, pa se i njihovi zahtevi broje u istom brojaču, a odgovor 429 prosleđuju korisniku. Brojač se uvećava atomski u MongoDB-u (kolekcija `rate_limits`, stari brojači se brišu automatski), pa je ograničenje tačno i pri istovremenim zahtevima. Prvo prekoračenje u svakom vremenskom prozoru beleži se u audit log (`RATE_LIMIT_EXCEEDED`). Interni zahtevi između servisa se ne broje.

### 5.3 Kontrola pristupa

Svaki endpoint proverava i ko šalje zahtev i da li sme da pristupi traženim podacima.

| Endpointi | Ko sme | Kako se proverava |
|---|---|---|
| `register`, `verify`, `login`, `login/verify`, `login/magic-link/*`, `password-reset/*` | svi | javni; ograničenje po IP adresi (5.2) |
| `POST /api/users/logout`, `/api/users/users/me`, `/users/me/quota`, `/users/me/quota-requests`, `/users/me/password` | prijavljeni korisnik | token (potpis, rok, poništenje, promena i istek lozinke); korisnik se uvek uzima iz tokena, pa se tuđi podaci ne mogu tražiti |
| `/api/users/admin/*` | administrator | token + uloga `admin` pročitana iz baze pri svakom zahtevu (403) |
| `/api/files/*` | prijavljeni korisnik | token se proverava kod Users servisa; folderi, datoteke i verzije se uvek traže sa uslovom `owner_id` = korisnik iz tokena, pa tuđa stavka vraća 404 kao da ne postoji |
| `/api/notifications/notifications` | prijavljeni korisnik | token se proverava kod Users servisa; čitaju se samo notifikacije sa `user_id` iz tokena |
| `/internal/*` | samo drugi servisi | Gateway ih ne propušta (404); servis traži `X-Internal-API-Key` (403) |
| `/health` | svi | ne vraća podatke o korisnicima |

Ako Users servis nije dostupan, Files i Notifications servis odbijaju zahtev (503) – pristup se nikada ne dozvoljava bez provere.

### 5.4 Ostalo

- CORS je dozvoljen samo za `http://localhost:5173`; preflight (`OPTIONS`) obrađuje Gateway (204).
- Zaglavlja u svim odgovorima: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- Verzija servera se ne prikazuje (`Server: nginx`).
- Provera rada Gateway-a: `GET /health` → `{"status":"ok","service":"api-gateway"}`.