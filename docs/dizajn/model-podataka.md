# Model podataka

Svaki servis ima sopstvenu bazu podataka (*database per service*). Servisi ne pristupaju tuđim bazama direktno, već samo preko API-ja servisa koji je vlasnik podataka.

## Users servis

**Baza:** MongoDB (`users_db`)

| Entitet | Kolekcija | Opis |
|---|---|---|
| User | `users` | Registrovani korisnik: lični podaci, heš lozinke, uloga, kvota skladišta. |
| RevokedToken | `revoked_tokens` | Poništeni JWT tokeni (nakon odjave), čuvaju se dok token ne istekne. |
| AuditLog | `audit_log` | Bezbednosni događaji (npr. zaključavanje naloga zbog istekle lozinke). |

**Zašto dokument-orijentisana baza:** korisnik je jedan samostalan dokument koji se uvek čita i menja u celini, a polja se menjaju kroz razvoj sistema (dodati su OTP, reset lozinke, kvota) bez promene šeme.

**Ugnježdeni privremeni podaci:** verifikacioni token, OTP kod i token za reset lozinke nisu posebni entiteti, već privremena polja u dokumentu korisnika. Uvek se čitaju zajedno sa korisnikom i brišu (`$unset`) nakon upotrebe ili isteka.

**TTL indeks:** `revoked_tokens` ima TTL indeks na polju `expires_at`, pa MongoDB sam briše zapis kada token ionako istekne.

## Files servis

**Baze:** MongoDB (`files_db`) za metapodatke i RustFS (S3 object store, bucket `files`) za sadržaj datoteka.

| Entitet | Gde se čuva | Opis |
|---|---|---|
| Item (folder) | MongoDB, kolekcija `items`, `type = "folder"` | Folder korisnika. |
| Item (datoteka) | MongoDB, kolekcija `items`, `type = "file"` | Metapodaci datoteke: naziv, veličina, tip sadržaja, verzija. |
| Sadržaj datoteke | RustFS, ključ `owner_id/uuid` | Bajtovi datoteke. Item ga referencira preko `storage_key`. |

**Jedna kolekcija za foldere i datoteke:** sadržaj foldera se dobavlja jednim upitom po `(owner_id, parent_id)` i vraća i foldere i datoteke zajedno.

**Hijerarhija (Array of Ancestors šablon):** svaki item čuva `parent_id` i niz `ancestors` (ID-jevi svih roditelja od korena). Putanja do foldera se dobija jednim upitom, bez rekurzije, za proizvoljnu dubinu.

**Razdvajanje metapodataka i sadržaja:** velike binarne datoteke se ne čuvaju u MongoDB-u, već u object store-u, koji je namenjen za to. MongoDB čuva samo male metapodatke koji se pretražuju i sortiraju.

**Verzije:** nova verzija zamenjuje sadržaj u object store-u i povećava brojač `version`. Prethodni sadržaj se briše, pa se istorija verzija trenutno ne čuva.

## Veze između entiteta

Veze između servisa su **logičke**: `owner_id` u Files servisu je ID korisnika iz Users servisa (string), bez stranog ključa između baza.

```mermaid
erDiagram
    USER ||--o{ REVOKED_TOKEN : "odjavom poništava"
    USER ||--o{ AUDIT_LOG : "ima događaje"
    USER ||--o{ ITEM : "vlasnik (owner_id)"
    ITEM ||--o{ ITEM : "folder sadrži (parent_id)"
    ITEM ||--o| FILE_CONTENT : "datoteka referencira (storage_key)"

    USER {
        ObjectId _id PK
        string email UK
    }
    REVOKED_TOKEN {
        string jti UK
        string user_id FK
    }
    AUDIT_LOG {
        ObjectId _id PK
        string user_id FK
    }
    ITEM {
        ObjectId _id PK
        string owner_id FK
        ObjectId parent_id FK
        string type
    }
    FILE_CONTENT {
        string storage_key PK
    }
```

Detaljni atributi svakog entiteta opisani su u `atributi.md`.