# Atributi entiteta

Oznake u koloni **Zaštita / indeks**:
- 🔒 osetljiv podatak, čuva se samo kao heš i nikad se ne vraća klijentu
- ⏱ privremeno polje, briše se nakon upotrebe ili isteka
- **UK** jedinstveni indeks, **IDX** običan indeks, **TTL** automatsko brisanje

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