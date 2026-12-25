# Atributi entiteta

Lozinke, kodovi i tokeni se nikad ne čuvaju u čitljivom obliku, već samo kao heš. Sva vremena su u UTC.

## Users servis

**User**
- `_id` – ID korisnika
- `first_name`, `last_name` – ime i prezime
- `email` – imejl adresa, jedinstvena
- `password_hash` – bcrypt heš lozinke
- `role` – uloga (`user` ili `admin`)
- `is_verified` – da li je nalog potvrđen
- `created_at` – vreme registracije
- `password_changed_at` – poslednja promena lozinke
- `password_expired_locked_at` – kada je prijava blokirana zbog istekle lozinke
- `storage_quota_bytes`, `storage_used_bytes` – kvota i zauzet prostor

Privremena polja, brišu se posle upotrebe:
- `verification_token_hash`, `verification_token_expires_at` – potvrda registracije
- `otp_hash`, `otp_expires_at`, `otp_attempts` – jednokratni kod i broj pokušaja
- `password_reset_token_hash`, `password_reset_expires_at` – reset lozinke
- `magic_link_token_hash`, `magic_link_expires_at` – magični link

Polja `password_reset_requested_at` i `magic_link_requested_at` pamte poslednji zahtev, da korisnik ne bi slao previše imejlova.

**RevokedToken**
- `jti` – ID tokena, jedinstven
- `user_id` – čiji je token
- `expires_at` – kada token ističe, tada baza sama briše zapis
- `revoked_at` – vreme odjave

**AuditLog**
- `user_id` – na koga se događaj odnosi
- `event` – vrsta događaja
- `created_at` – vreme događaja
- dodatni podaci zavise od događaja, na primer `admin_id` i `request_id`

**QuotaRequest**
- `user_id` – ko je poslao zahtev
- `current_quota_bytes`, `requested_quota_bytes` – trenutna i tražena kvota
- `status` – na čekanju, odobren ili odbijen
- `created_at`, `resolved_at` – vreme slanja i rešavanja
- `resolved_by` – administrator koji je rešio zahtev

**RateLimit**
- `_id` – ID korisnika i vremenski period
- `count` – broj zahteva u tom periodu
- `expires_at` – kada baza sama briše zapis

## Files servis

**Item** (folder i datoteka)
- `_id` – ID stavke
- `name` – naziv, jedinstven u okviru foldera
- `type` – `folder` ili `file`
- `owner_id` – vlasnik, uzima se iz tokena
- `parent_id` – roditeljski folder, `null` za korenski
- `ancestors` – svi folderi iznad stavke
- `created_at`, `updated_at` – vreme kreiranja i poslednje izmene

Samo datoteka ima još:
- `size` – veličina u bajtovima
- `content_type` – tip sadržaja
- `storage_key` – ključ sadržaja u RustFS-u
- `sha256` – kontrolna suma za proveru integriteta
- `version` – broj verzije

**StorageSync**
- `user_id` – korisnik kome treba uskladiti zauzeće
- `requested_at` – kada je zabeleženo

## Notifications servis

**Notification**
- `user_id` – kome je namenjena (partition key)
- `notification_id` – ID koji sadrži i vreme (clustering key, najnovije prvo)
- `type` – vrsta obaveštenja
- `message` – tekst
- `is_read` – da li je pročitano

## Sharing servis – planirano

- **User**: `user_id`, `full_name`
- **Group**: `group_id`, `name`, `created_at`
- **Item**: `item_id`, `type`, `name`, `owner_id`, `owner_name`

## Analytics servis – planirano

- **ActivityEvent**: `_id`, `user_id`, `type`, `item_id`, `data`, `source`, `occurred_at`
- **UserAnalytics**: `_id`, `total_storage_bytes`, `files_by_type`, `shared_with_me_count`, `last_event_id`, `updated_at`
- **FileAccessStats**: `_id`, `user_id`, `file_name`, `access_count`, `last_accessed_at`
