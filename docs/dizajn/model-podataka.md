# Model podataka

Svaki servis ima sopstvenu bazu podataka (*database per service*). Servisi ne pristupaju tuđim bazama direktno, već samo preko API-ja servisa koji je vlasnik podataka.

## Pregled servisa i baza

| Servis | Baza | Tip baze | Status |
|---|---|---|---|
| Users | MongoDB (`users_db`) | dokument-orijentisana | implementirano |
| Files | MongoDB (`files_db`) + RustFS (bucket `files`) | dokument-orijentisana + object store | implementirano |
| Notifications | Cassandra (keyspace `notifications`) | wide-column | implementirano |
| Sharing | Neo4j | graf | planirano |
| Analytics | MongoDB (`analytics_db`) | dokument-orijentisana (event store + projekcije) | planirano |

```mermaid
flowchart LR
    U[Users servis] --- UDB[(MongoDB users_db)]
    F[Files servis] --- FDB[(MongoDB files_db)]
    F --- S3[(RustFS object store)]
    N[Notifications servis] --- NDB[(Cassandra)]
    S[Sharing servis] --- SDB[(Neo4j)]
    A[Analytics servis] --- ADB[(MongoDB analytics_db)]
```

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
| Item (datoteka) | MongoDB, kolekcija `items`, `type = "file"` | Metapodaci datoteke: naziv, veličina, tip sadržaja, verzija, SHA-256 kontrolna suma sadržaja (`sha256`). |

**Jedna kolekcija za foldere i datoteke:** sadržaj foldera se dobavlja jednim upitom po `(owner_id, parent_id)` i vraća i foldere i datoteke zajedno.

**Hijerarhija (Array of Ancestors šablon):** svaki item čuva `parent_id` i niz `ancestors` (ID-jevi svih roditelja od korena). Putanja do foldera se dobija jednim upitom, bez rekurzije, za proizvoljnu dubinu.

**Razdvajanje metapodataka i sadržaja:** velike binarne datoteke se ne čuvaju u MongoDB-u, već u object store-u, koji je namenjen za to. MongoDB čuva samo male metapodatke koji se pretražuju i sortiraju.

**Verzije:** nova verzija zamenjuje sadržaj u object store-u i povećava brojač `version`. Prethodni sadržaj se briše, pa se istorija verzija trenutno ne čuva.

**Integritet:** polje `sha256` se računa pri svakom otpremanju i novoj verziji; poređenjem sa sumom ponovo izračunatom iz object store-a otkriva se izmenjen ili oštećen sadržaj.

### Veze između entiteta (Users i Files)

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

## Sharing servis

**Baza:** Neo4j (graf baza)

| Entitet | Vrsta u grafu | Opis |
|---|---|---|
| User | čvor `:User` | Korisnik (samo ID i ime, kopija iz Users servisa). |
| Group | čvor `:Group` | Grupa korisnika koju je kreirao neki korisnik. |
| SharedItem | čvor `:Item` | Folder ili datoteka koja je podeljena (ID, naziv, tip, vlasnik). |
| Vlasništvo grupe | veza `(:User)-[:OWNS]->(:Group)` | Ko je kreirao grupu. |
| Članstvo | veza `(:User)-[:MEMBER_OF]->(:Group)` | Koji korisnici pripadaju grupi. |
| Dozvola pristupa | veza `(:User\|:Group)-[:CAN_ACCESS]->(:Item)` | Pojedinačnom korisniku ili celoj grupi je dozvoljen pristup. |

**Zašto graf baza:** pitanje „da li korisnik X ima pristup stavci Y“ je putanja u grafu: direktno `X → Y` ili preko grupe `X → grupa → Y`. Graf baza takve putanje pronalazi jednim upitom, bez spajanja više tabela.

**Nasleđivanje pristupa:** pristup folderu važi i za sav njegov sadržaj. Files servis prilikom provere šalje ID stavke i njen niz `ancestors`, a Sharing proverava da li korisnik ima pristup bilo kojoj od tih stavki.

**Kopija naziva i vlasnika (CQRS, zahtev 2.11):** čvor `:Item` čuva naziv datoteke i ime vlasnika, da se pri prikazu „podeljeno sa mnom“ ne bi svaki put pozivali Files i Users servis. Kopija se ažurira na osnovu događaja (npr. preimenovanje datoteke).

```mermaid
flowchart LR
    A((User: Ana)) -- OWNS --> G((Group: Tim))
    B((User: Marko)) -- MEMBER_OF --> G
    G -- CAN_ACCESS --> P[Item: folder Projekat]
    A -- CAN_ACCESS --> D[Item: plan.pdf]
```

## Notifications servis

**Baza:** Cassandra (keyspace `notifications`)

| Entitet | Tabela | Opis |
|---|---|---|
| Notification | `notifications_by_user` | Notifikacija za korisnika (deljenje, nova verzija, dodata datoteka u deljeni folder). |

**Zašto wide-column baza:** notifikacija ima mnogo, stalno se dodaju, a čitaju se uvek na isti način: „sve notifikacije jednog korisnika, najnovije prve“. Tabela je modelovana prema tom upitu (*query-first* dizajn): particija je korisnik, a redovi u particiji su sortirani po vremenu.

## Analytics servis

**Baza:** MongoDB (`analytics_db`)

| Entitet | Kolekcija | Opis |
|---|---|---|
| ActivityEvent | `events` | Nepromenljiv događaj o aktivnosti korisnika (otpremanje, preuzimanje, preimenovanje, brisanje, deljenje, opoziv deljenja, operacije nad folderima i grupama). |
| UserAnalytics | `user_analytics` | Unapred izračunata analitika korisnika (projekcija). |
| FileAccessStats | `file_access_stats` | Broj pristupa po datoteci, za „pet najčešće korišćenih datoteka“ (projekcija). |

**Event sourcing (zahtev 2.14):** istorija aktivnosti se čuva kao niz događaja koji se samo dodaju i nikad ne menjaju. Istorija korisnika je upravo lista njegovih događaja.

**CQRS (zahtev 2.15):** analitike (zauzeće, broj datoteka po tipu, najčešće korišćene datoteke, broj podeljenih datoteka) se ne računaju iz svih događaja pri svakom prikazu, već se pri svakom novom događaju ažuriraju projekcije `user_analytics` i `file_access_stats`. Upis (događaji) i čitanje (projekcije) su razdvojeni.

```mermaid
flowchart LR
    E[Događaj iz drugog servisa] --> EV[(events)]
    EV --> P1[(user_analytics)]
    EV --> P2[(file_access_stats)]
    P1 --> R[Prikaz analitike]
    P2 --> R
```

Detaljni atributi svakog entiteta opisani su u `atributi.md`.