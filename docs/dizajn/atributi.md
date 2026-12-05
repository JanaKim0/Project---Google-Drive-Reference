# Atributi entiteta

Oznake u koloni **Zaštita / indeks**:
- 🔒 osetljiv podatak, čuva se samo kao heš i nikad se ne vraća klijentu
- ⏱ privremeno polje, briše se nakon upotrebe ili isteka
- **UK** jedinstveni indeks, **IDX** običan indeks, **TTL** automatsko brisanje
- **PK (partition)** / **CK (clustering)** ključevi Cassandra tabele

## Users servis (MongoDB `users_db`)

### User (`users`)

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | ObjectId | da | Identifikator korisnika. | PK |
| `first_name` | string (2–50) | da | Ime. | whitelist validacija |
| `last_name` | string (2–50) | da | Prezime. | whitelist validacija |
| `email` | string (≤254) | da | Imejl adresa, čuva se malim slovima. | **UK** |
| `password_hash` | string | da | bcrypt heš lozinke (sa salt-om). | 🔒 |
| `role` | string | da | Uloga korisnika (`user`). | |
| `is_verified` | bool | da | Da li je nalog potvrđen preko imejla. | |
| `created_at` | datetime (UTC) | da | Vreme registracije. | |
| `password_changed_at` | datetime (UTC) | da | Poslednja promena lozinke (minimalna i maksimalna starost lozinke, poništavanje starih tokena). | |
| `password_expired_locked_at` | datetime (UTC) | ne | Kada je prijava blokirana zbog istekle lozinke. | ⏱ |
| `storage_quota_bytes` | int | da | Kvota skladišta u bajtovima (podrazumevano 1 GB). | |
| `storage_used_bytes` | int | da | Zauzet prostor u bajtovima, menja se atomično (`$inc`). | |
| `verification_token_hash` | string | ne | SHA-256 heš tokena za potvrdu registracije. | 🔒 ⏱ |
| `verification_token_expires_at` | datetime (UTC) | ne | Rok važenja tokena za potvrdu. | ⏱ |
| `otp_hash` | string | ne | bcrypt heš jednokratnog koda za prijavu. | 🔒 ⏱ |
| `otp_expires_at` | datetime (UTC) | ne | Rok važenja OTP koda. | ⏱ |
| `otp_attempts` | int | ne | Broj pokušaja unosa OTP koda. | ⏱ |
| `password_reset_token_hash` | string | ne | SHA-256 heš tokena za reset lozinke. | 🔒 ⏱ |
| `password_reset_expires_at` | datetime (UTC) | ne | Rok važenja tokena za reset. | ⏱ |
| `password_reset_requested_at` | datetime (UTC) | ne | Vreme poslednjeg zahteva za reset (ograničenje učestalosti). | |

### RevokedToken (`revoked_tokens`)

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | ObjectId | da | Identifikator zapisa. | PK |
| `jti` | string | da | Jedinstveni ID poništenog JWT tokena. | **UK** |
| `user_id` | string | da | Korisnik čiji je token poništen. | |
| `expires_at` | datetime (UTC) | da | Kada token ionako ističe. | **TTL** |
| `revoked_at` | datetime (UTC) | da | Vreme odjave. | |

### AuditLog (`audit_log`)

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | ObjectId | da | Identifikator događaja. | PK |
| `user_id` | string | da | Korisnik na koga se događaj odnosi. | **IDX** (`user_id`, `created_at`) |
| `event` | string | da | Tip događaja, npr. `ACCOUNT_LOCKED_PASSWORD_EXPIRED`. | bez ličnih podataka |
| `created_at` | datetime (UTC) | da | Vreme događaja. | **IDX** |

## Files servis (MongoDB `files_db` + RustFS)

### Item (`items`) – zajednički atributi foldera i datoteke

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | ObjectId | da | Identifikator stavke. | PK |
| `name` | string (1–255) | da | Naziv; bez `/`, `\`, kontrolnih znakova, `.` i `..`. | **UK** (`owner_id`, `parent_id`, `name`) posebno za foldere i za datoteke |
| `type` | string | da | `folder` ili `file`. | |
| `owner_id` | string | da | ID vlasnika iz Users servisa; uzima se iz tokena, nikad iz zahteva. | **IDX** (`owner_id`, `parent_id`) |
| `parent_id` | ObjectId / null | da | Roditeljski folder; `null` je korenski folder. | **IDX** |
| `ancestors` | ObjectId[] | da | ID-jevi svih roditelja od korena (Array of Ancestors). | |
| `created_at` | datetime (UTC) | da | Vreme kreiranja. | |
| `updated_at` | datetime (UTC) | da | Vreme poslednje izmene (preimenovanje, nova verzija). | |

### Item – dodatni atributi datoteke (`type = "file"`)

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `size` | int | da | Veličina u bajtovima (najviše `MAX_UPLOAD_SIZE_BYTES`). | provera kvote pre otpremanja |
| `content_type` | string | da | MIME tip, određen prema ekstenziji. | |
| `storage_key` | string | da | Ključ objekta u RustFS-u (`owner_id/uuid`). | ne izlaže se klijentu |
| `version` | int | da | Broj trenutne verzije, počinje od 1. | |

### Sadržaj datoteke (RustFS, bucket `files`)

| Atribut | Tip | Opis |
|---|---|---|
| ključ | string | Jednak `storage_key`; nasumični UUID, pa se iz ključa ne može pogoditi tuđa datoteka. |
| sadržaj | bajtovi | Binarni sadržaj datoteke. |
| Content-Type | string | MIME tip, isti kao `content_type`. |

## Sharing servis (Neo4j) – planirano

### Čvor `:User`

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `user_id` | string | da | ID korisnika iz Users servisa. | **UK** (constraint) |
| `full_name` | string | da | Ime i prezime, kopija za prikaz (CQRS). | ažurira se događajem |

### Čvor `:Group`

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `group_id` | string (UUID) | da | Identifikator grupe. | **UK** (constraint) |
| `name` | string (1–100) | da | Naziv grupe. | jedinstven za istog vlasnika |
| `created_at` | datetime (UTC) | da | Vreme kreiranja. | |

### Čvor `:Item`

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `item_id` | string | da | ID foldera ili datoteke iz Files servisa. | **UK** (constraint) |
| `type` | string | da | `folder` ili `file`. | |
| `name` | string | da | Naziv, kopija za prikaz „podeljeno sa mnom“ (CQRS). | ažurira se pri preimenovanju |
| `owner_id` | string | da | ID vlasnika. | **IDX** |
| `owner_name` | string | da | Ime vlasnika, kopija za prikaz (CQRS). | |

### Veze

| Veza | Atributi | Opis |
|---|---|---|
| `(:User)-[:OWNS]->(:Group)` | `created_at` | Korisnik je kreirao grupu i jedini je može menjati. |
| `(:User)-[:MEMBER_OF]->(:Group)` | `added_at` | Korisnik je član grupe. |
| `(:User\|:Group)-[:CAN_ACCESS]->(:Item)` | `granted_at`, `granted_by` | Dozvola pristupa; dodeljuje je samo vlasnik stavke. |

## Notifications servis (Cassandra, keyspace `notifications`)

### Notification (`notifications_by_user`)

| Atribut | Tip | Obavezno | Opis | Ključ |
|---|---|---|---|---|
| `user_id` | text | da | Korisnik kome je notifikacija namenjena. | **PK (partition)** |
| `notification_id` | timeuuid | da | Jedinstveni ID koji sadrži i vreme nastanka. | **CK (clustering)**, `DESC` |
| `type` | text | da | Vrsta: `SHARED_WITH_YOU`, `FILE_ADDED_TO_SHARED_FOLDER`, `NEW_FILE_VERSION`. | |
| `message` | text | da | Tekst notifikacije za prikaz. | |
| `is_read` | boolean | da | Da li je korisnik pročitao notifikaciju. | |

**Obrazloženje ključeva:** jedini upit je „notifikacije jednog korisnika, najnovije prve“.
- `user_id` kao partition key: sve notifikacije jednog korisnika su u istoj particiji (jedan čvor), pa se čitaju bez pretrage celog klastera.
- `notification_id` (timeuuid) kao clustering key sa `DESC` redosledom: redovi su već sortirani od najnovijeg, pa nije potrebno sortiranje pri čitanju. Timeuuid je jedinstven i kada dve notifikacije nastanu u istoj milisekundi.

## Analytics servis (MongoDB `analytics_db`) – planirano

### ActivityEvent (`events`) – event store

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | string (UUID) | da | ID događaja, dodeljuje ga servis koji objavljuje događaj. | PK; isti događaj se ne upisuje dva puta |
| `user_id` | string | da | Korisnik koji je izvršio aktivnost. | **IDX** (`user_id`, `occurred_at`) |
| `type` | string | da | `FILE_UPLOADED`, `FILE_DOWNLOADED`, `ITEM_RENAMED`, `ITEM_DELETED`, `ITEM_SHARED`, `SHARE_REVOKED`, `FOLDER_CREATED`, `GROUP_CHANGED`… | |
| `item_id` | string | ne | Folder ili datoteka na koju se događaj odnosi. | |
| `data` | object | ne | Dodatni podaci zavisno od tipa (naziv, veličina, MIME tip, primalac deljenja). | bez osetljivih podataka |
| `source` | string | da | Servis koji je objavio događaj (`files`, `sharing`). | |
| `occurred_at` | datetime (UTC) | da | Vreme aktivnosti. | **IDX** |

Događaji se samo dodaju; ne menjaju se i ne brišu.

### UserAnalytics (`user_analytics`) – projekcija

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | string | da | ID korisnika. | PK |
| `total_storage_bytes` | int | da | Ukupno zauzeće skladišta. | |
| `files_by_type` | object (tip → broj) | da | Broj datoteka po MIME tipu, npr. `{"image/png": 4}`. | |
| `shared_with_me_count` | int | da | Broj datoteka podeljenih sa korisnikom. | |
| `last_event_id` | string | da | Poslednji obrađen događaj. | sprečava dvostruku obradu |
| `updated_at` | datetime (UTC) | da | Poslednje ažuriranje projekcije. | |

### FileAccessStats (`file_access_stats`) – projekcija

| Atribut | Tip | Obavezno | Opis | Zaštita / indeks |
|---|---|---|---|---|
| `_id` | string | da | ID datoteke. | PK |
| `user_id` | string | da | Korisnik čiji se pristupi broje. | **IDX** (`user_id`, `access_count` DESC) |
| `file_name` | string | da | Naziv datoteke za prikaz. | ažurira se pri preimenovanju |
| `access_count` | int | da | Broj pristupa (preuzimanja/pregleda). | |
| `last_accessed_at` | datetime (UTC) | da | Vreme poslednjeg pristupa. | |

Indeks (`user_id`, `access_count` DESC) omogućava upit „pet datoteka kojima je korisnik najčešće pristupao“ bez sortiranja svih zapisa.