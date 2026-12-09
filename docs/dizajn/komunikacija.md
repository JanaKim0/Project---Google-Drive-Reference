# Komunikacija između servisa

Servisi ne pristupaju tuđim bazama podataka (*database per service*) — sva razmena ide preko API-ja. Ovaj dokument opisuje **sinhronu** komunikaciju (REST preko HTTP/JSON), a asinhrona je opisana u odeljku 2.

## 1. Sinhrona komunikacija (REST)

Sinhroni poziv se koristi kada pozivalac **ne može da nastavi bez odgovora**: mora da zna ko je korisnik i da li ima dovoljno prostora pre nego što primi datoteku. Pozivi se šalju pomoću biblioteke `httpx` preko jednog deljenog klijenta po servisu (ponovno korišćenje konekcija) sa ograničenim vremenom čekanja.

### 1.1 Pregled veza

| Pozivalac | Pozvani servis | Endpoint | Svrha | Zaštita |
|---|---|---|---|---|
| Frontend | Users, Files, Notifications | javni REST endpointi | rad korisnika | JWT (`Authorization: Bearer`) |
| Files | Users | `GET /users/me` | provera tokena (introspekcija) | token korisnika |
| Notifications | Users | `GET /users/me` | provera tokena (introspekcija) | token korisnika |
| Files | Users | `GET /health` | provera spremnosti Users servisa (u sopstvenom `/health`) | – |
| Notifications | Users | `GET /health` | provera spremnosti Users servisa (u sopstvenom `/health`) | – |
| Files | Users | `POST /internal/users/{user_id}/storage/reserve` | rezervacija prostora pre otpremanja | `X-Internal-Api-Key` |
| Files | Users | `POST /internal/users/{user_id}/storage/release` | oslobađanje prostora | `X-Internal-Api-Key` |
| Files | Users | `PUT /internal/users/{user_id}/storage/usage` | usklađivanje zauzeća sa stvarnim stanjem | `X-Internal-Api-Key` |
| Files | RustFS | S3 API (`put_object`, `remove_object`) | čuvanje sadržaja datoteka | access/secret ključ |
| Sharing *(planirano)* | Files | provera vlasništva stavke | samo vlasnik može da deli | `X-Internal-Api-Key` |
| Files *(planirano)* | Sharing | provera prava pristupa deljenoj stavci | pristup tuđim datotekama | `X-Internal-Api-Key` |

Sve veze bez oznake *(planirano)* su implementirane. Veze sa Sharing servisom uvode se zajedno sa deljenjem (E-15) i koristiće isti način rada (deljeni klijent, timeout, `X-Internal-Api-Key`).

```mermaid
flowchart LR
    FE[Frontend] -->|JWT| U[Users servis]
    FE -->|JWT| F[Files servis]
    FE -->|JWT| N[Notifications servis]
    F -->|GET /users/me, /health| U
    N -->|GET /users/me, /health| U
    F -->|reserve / release / usage<br/>X-Internal-Api-Key| U
    F -->|S3 API| S[(RustFS)]
    SH[Sharing servis] -.->|planirano| F
    F -.->|planirano| SH
```

### 1.2 Endpointi

#### `GET /users/me` — introspekcija tokena

Files i Notifications ne proveravaju JWT sami, već ga prosleđuju Users servisu. Tako odjava i promena lozinke (crna lista `revoked_tokens`) važe u **svim** servisima odmah.

| Odgovor Users servisa | Šta pozivalac vraća korisniku |
|---|---|
| `200 {id, role, ...}` | nastavlja obradu; koristi samo `id` i `role` |
| `401` | `401 Niste prijavljeni ili je sesija istekla.` |
| bilo koji drugi status | `503 Servis za korisnike trenutno nije dostupan.` |
| `200`, ali neispravno telo (nije JSON, nema `id` / `role`) | `503` |
| greška mreže / timeout | `503` |

#### `GET /health` — provera spremnosti

Files i Notifications u svom `/health` proveravaju sopstvenu bazu i sinhrono pozivaju `GET /health` Users servisa. Users vraća `503` ako mu baza nije dostupna.

| Stanje | Odgovor `/health` |
|---|---|
| baza i Users servis rade | `200 {"status": "ok", "database": "ok", "users_service": "ok"}` |
| baza ili Users servis ne rade | `503 {"status": "unavailable", ...}` sa oznakom šta ne radi |

Docker healthcheck na osnovu `503` označava kontejner kao `unhealthy`, a `depends_on: service_healthy` pri pokretanju čeka da zavisnosti budu zaista spremne.

#### `POST /internal/users/{user_id}/storage/reserve`

- Telo: `{"size_bytes": <broj>}`
- Rezervacija je **atomska**: jedan `find_one_and_update` sa uslovom `storage_used_bytes + size_bytes <= storage_quota_bytes` i `$inc`. Dva istovremena otpremanja ne mogu zajedno da prekorače kvotu.

| Odgovor | Značenje | Files vraća korisniku |
|---|---|---|
| `200` | prostor rezervisan | nastavlja otpremanje |
| `409` | nema dovoljno prostora | `507 Insufficient Storage` |
| `403` | pogrešan ili nedostaje interni ključ | `503` |
| `404` | korisnik ne postoji | `503` |
| greška / timeout | Users nedostupan | `503` |

#### `POST /internal/users/{user_id}/storage/release`

- Telo: `{"size_bytes": <broj>}`; vrednost nikad ne pada ispod 0 (`$max`).
- Poziva se pri kompenzaciji (neuspelo otpremanje) i kada nova verzija datoteke ima manju veličinu.
- Ako poziv ne uspe, glavna operacija se ne prekida (već je završena ili poništena), a Files servis beleži korisnika u kolekciju `storage_sync_pending`. Zauzeće se ispravlja pri sledećem otpremanju (vidi `PUT .../storage/usage`).

#### `PUT /internal/users/{user_id}/storage/usage`

- Telo: `{"used_bytes": <broj>}` – postavlja **tačnu** vrednost zauzeća, ne menja je za razliku.
- Files servis ga poziva na početku otpremanja datoteke ili nove verzije, **samo ako** za korisnika postoji oznaka u `storage_sync_pending`. Vrednost je zbir veličina svih datoteka korisnika u Files bazi (`$group` + `$sum`).
- Operacija je **idempotentna**: ponovni poziv daje isti rezultat, pa je bezbedno ponavljati je dok ne uspe (za razliku od `release`, čije bi ponavljanje oslobodilo prostor dva puta).
- Oznaka se briše tek posle uspešnog odgovora, i to samo ako u međuvremenu nije zabeležen novi neuspeh. Ako Users nije dostupan, oznaka ostaje za sledeći pokušaj.

| Odgovor | Značenje |
|---|---|
| `200` | zauzeće postavljeno, oznaka se briše |
| `403` | pogrešan ili nedostaje interni ključ |
| `404` | korisnik ne postoji |
| `422` | neispravna vrednost (negativan broj, tekst) |

Ograničenje: ako isti korisnik **istovremeno** otprema drugu datoteku, zbir ne uključuje datoteku koja još nije upisana, pa zauzeće može biti privremeno manje od stvarnog. Odstupanje je malo i ispravlja se sledećim usklađivanjem.

### 1.3 Vreme čekanja i otkazi

- **Timeout:** `USERS_SERVICE_TIMEOUT_SECONDS=3`. Bez ograničenja bi spor Users servis zauzeo sve radne niti Files servisa.
- **Isti način poziva u oba servisa:** Files i Notifications koriste isti modul `app/auth.py` – jedan deljeni `httpx` klijent po servisu, isti timeout iz konfiguracije i istu obradu grešaka (`401` se prosleđuje, sve ostalo je `503`).
- **Fail closed:** ako Users ne odgovara, zahtev se **odbija** (`503`), a ne propušta bez provere tokena. Bezbednost je važnija od dostupnosti.
- **Bez automatskog ponavljanja za `reserve`:** operacija nije idempotentna — ponovni poziv posle timeout-a mogao bi da rezerviše prostor dva puta.
- **Usklađivanje umesto ponavljanja `release`:** neuspelo oslobađanje se ne ponavlja, već se beleži i kasnije ispravlja idempotentnim postavljanjem tačne vrednosti (`storage/usage`).
- **Interni endpointi** su zaštićeni ključem `X-Internal-Api-Key`, koji se poredi sa `secrets.compare_digest` (zaštita od *timing* napada). Korisnički JWT nije dovoljan za njih.
- **Kompenzacija:** otpremanje ima tri koraka (rezervacija → RustFS → MongoDB). Ako neki korak ne uspe, prethodni se poništavaju obrnutim redom (`remove_object`, `release`).

### 1.4 Dijagram sekvence — otpremanje datoteke

Posle svakog `alt` bloka sa greškom nastavlja se uspešan tok.

```mermaid
sequenceDiagram
    autonumber
    actor K as Korisnik (frontend)
    participant F as Files servis
    participant U as Users servis
    participant S as RustFS
    participant M as MongoDB (files)

    K->>F: POST /folders/{id}/files (Bearer token, datoteka)
    F->>U: GET /users/me (Bearer token)
    alt token nevažeći
        U-->>F: 401
        F-->>K: 401
    else Users ne odgovara (timeout 3 s)
        F-->>K: 503
    end
    U-->>F: 200 {id, role}
    opt ranije oslobađanje nije uspelo (oznaka u storage_sync_pending)
        F->>M: zbir veličina datoteka korisnika
        F->>U: PUT /internal/users/{id}/storage/usage (used_bytes)
    end
    F->>F: provera foldera, naziva, veličine i duplikata
    F->>U: POST /internal/users/{id}/storage/reserve (size_bytes)
    alt nema dovoljno prostora
        U-->>F: 409
        F-->>K: 507
    end
    U-->>F: 200 (prostor rezervisan)
    F->>S: put_object(owner_id/uuid)
    alt skladište nedostupno
        S--xF: greška
        F->>U: POST .../storage/release (kompenzacija)
        F-->>K: 503
    end
    S-->>F: OK
    F->>M: insert_one(metapodaci)
    alt isti naziv u međuvremenu (DuplicateKeyError)
        F->>S: remove_object (kompenzacija)
        F->>U: POST .../storage/release (kompenzacija)
        F-->>K: 409
    end
    F-->>K: 201 podaci o datoteci
```

### 1.5 Zašto sinhrono i koja je cena

| Prednost | Mana | Kako je ublaženo |
|---|---|---|
| odgovor je odmah poznat (korisnik, kvota) | Files i Notifications zavise od dostupnosti Users servisa | timeout, `503` sa jasnom porukom, `/health` |
| jednostavna implementacija i otklanjanje grešaka | svaki zahtev ima jedan poziv više (latencija) | deljeni HTTP klijent, mali odgovori |
| jedinstveno mesto za proveru tokena i kvote | greška u lancu prekida ceo zahtev | kompenzacione akcije |

Sve što **ne zahteva trenutni odgovor** (obaveštenja, analitika, usklađivanje kvote) prebacuje se na asinhronu komunikaciju, da kvar jednog servisa ne bi blokirao ostale.

## 2. Asinhrona komunikacija (događaji)

Asinhrono se šalje sve za šta pozivalac **ne čeka odgovor**: obaveštenja, analitika i usklađivanje kopija podataka između servisa. Servis koji objavi događaj ne zna ko ga sluša, pa kvar Notifications ili Analytics servisa ne blokira rad sa datotekama.

### 2.1 Izbor brokera: NATS (JetStream)

| Kriterijum | NATS JetStream | RabbitMQ | Kafka |
|---|---|---|---|
| obrađeno na predmetu | da | ne | ne |
| pokretanje | jedan kontejner, mala potrošnja | jedan kontejner, više konfiguracije | više komponenti, zahtevno |
| teme sa džokerima (`files.>`) | da | delimično (topic exchange) | ne |
| trajno čuvanje i ponovno čitanje | da (stream) | ograničeno | da |
| grupe potrošača | da (*queue group* / durable consumer) | da | da (consumer group) |

**Obrazloženje:** NATS je lagan i pokrivaju ga materijali predmeta. JetStream čuva poruke na disku, pa se poruka ne gubi ako je potrošač privremeno ugašen: kada se vrati, nastavlja od poslednje potvrđene poruke. Ponovno čitanje stream-a od početka omogućava i da se projekcije Analytics servisa izgrade iznova (*event sourcing*).

### 2.2 Format poruke (zajednički omotač)

Svaki događaj ima isti omotač. Analytics ga čuva **bez izmena** u kolekciji `events`, pa je `event_id` ujedno i `_id` u event store-u.

| Polje | Tip | Opis |
|---|---|---|
| `event_id` | UUID | jedinstveni ID događaja; služi za idempotentnost i deduplikaciju (`Nats-Msg-Id`) |
| `type` | string | tip događaja, npr. `FILE_UPLOADED` |
| `version` | int | verzija šeme poruke, da bi se format menjao bez lomljenja potrošača |
| `source` | string | servis koji je objavio događaj (`files`, `sharing`, `users`) |
| `occurred_at` | datetime (UTC) | kada se događaj desio |
| `user_id` | string | korisnik koji je izvršio akciju |
| `item_id` | string \| null | stavka na koju se događaj odnosi |
| `data` | object | dodatni podaci zavisno od tipa (naziv, veličina, MIME tip, primalac…) |

Primer:

```json
{
  "event_id": "7f1c2e9a-3b4d-4c55-9a10-2f6d8e1b0c77",
  "type": "FILE_UPLOADED",
  "version": 1,
  "source": "files",
  "occurred_at": "2026-12-05T14:32:10Z",
  "user_id": "665f1a2b3c4d5e6f7a8b9c0d",
  "item_id": "6660aa11bb22cc33dd44ee55",
  "data": { "name": "izvestaj.pdf", "size": 48213, "content_type": "application/pdf", "parent_id": "6660aa00bb22cc33dd44ee00" }
}
```

### 2.3 Događaji, izdavači i pretplatnici

| Tema (subject) | `type` | Izdavač | Pretplatnici i šta rade |
|---|---|---|---|
| `users.user.registered` | `USER_REGISTERED` | Users | Sharing — kreira čvor `:User` |
| `users.user.updated` | `USER_UPDATED` | Users | Sharing — ažurira kopije `full_name` / `owner_name` (CQRS) |
| `files.folder.created` | `FOLDER_CREATED` | Files | Analytics — događaj u `events` |
| `files.file.uploaded` | `FILE_UPLOADED` | Files | Analytics — `total_storage_bytes`, `files_by_type`; Notifications — `FILE_ADDED_TO_SHARED_FOLDER` korisnicima kojima je folder deljen |
| `files.file.version_created` | `NEW_FILE_VERSION` | Files | Notifications — `NEW_FILE_VERSION`; Analytics — razlika u veličini |
| `files.file.downloaded` | `FILE_DOWNLOADED` | Files | Analytics — `file_access_stats` (top 5 datoteka) |
| `files.item.renamed` | `ITEM_RENAMED` | Files | Sharing — ažurira kopiju naziva na čvoru `:Item`; Analytics |
| `files.item.deleted` | `ITEM_DELETED` | Files | Sharing — briše čvor i veze `CAN_ACCESS`; Analytics — umanjuje statistiku |
| `files.storage.release_requested` | `STORAGE_RELEASE_REQUESTED` | Files | Users — oslobađa prostor (ponavlja se dok ne uspe) |
| `sharing.item.shared` | `ITEM_SHARED` | Sharing | Notifications — `SHARED_WITH_YOU`; Analytics — `shared_with_me_count` |
| `sharing.share.revoked` | `SHARE_REVOKED` | Sharing | Analytics — umanjuje `shared_with_me_count` |
| `sharing.group.changed` | `GROUP_CHANGED` | Sharing | Analytics |

Napomene:
- Za `FILE_ADDED_TO_SHARED_FOLDER` Notifications mora da zna kome je folder deljen. Taj podatak ima samo Sharing, pa ga Notifications pita sinhrono (*planirani* interni endpoint Sharing servisa) kada primi `FILE_UPLOADED`.
- `STORAGE_RELEASE_REQUESTED` je potpuno rešenje za neuspelo oslobađanje: JetStream čuva poruku dok je Users ne obradi i potvrdi. Do uvođenja brokera ovo ograničenje je ublaženo sinhronim usklađivanjem (odeljak 1.2, `storage/usage`).

```mermaid
flowchart LR
    U[Users] -->|users.*| B{{NATS JetStream}}
    F[Files] -->|files.*| B
    SH[Sharing] -->|sharing.*| B
    B -->|users.*, files.item.*| SH
    B -->|files.file.*, sharing.item.shared| N[Notifications]
    B -->|files.>, sharing.>| A[Analytics]
    B -->|files.storage.release_requested| U
```

### 2.4 Garancije isporuke i idempotentnost

- **At-least-once:** potrošač šalje potvrdu (*ack*) tek **posle** upisa u svoju bazu. Ako padne pre potvrde, JetStream ponovo isporučuje poruku.
- Zato isti događaj može stići **dva puta**, i potrošači moraju biti idempotentni:
  - **Analytics** — `event_id` je `_id` u `events` (jedinstven), a projekcije pamte `last_event_id`, pa se duplikat ignoriše.
  - **Users** — oslobađanje prostora pamti obrađene `event_id` vrednosti, da se prostor ne oslobodi dvaput.
  - **Sharing** — operacije su po prirodi idempotentne (`MERGE` čvora, postavljanje naziva).
  - **Notifications** — izdavač šalje `Nats-Msg-Id = event_id`, pa JetStream odbacuje duplo objavljivanje. Retki duplikat pri ponovnoj isporuci je prihvatljiv (korisnik vidi isto obaveštenje dva puta, bez gubitka podataka).
- **Durable consumer po servisu:** svaki servis ima svog trajnog potrošača, pa svako dobija sve poruke. Više instanci istog servisa deli poruke kao *queue group*.
- **Neuspešne poruke:** posle više pokušaja (`max_deliver`) poruka se loguje i ne blokira ostale.
- **Redosled** je garantovan unutar jedne teme, što je dovoljno: na primer, `ITEM_RENAMED` i `ITEM_DELETED` iste stavke stižu redom.

### 2.5 Bezbednost

- Svaki servis se na NATS prijavljuje **sopstvenim nalogom** sa najmanjim potrebnim pravima: Files sme da objavljuje samo na `files.>`, Sharing samo na `sharing.>`, Notifications samo da čita. Tako kompromitovan servis ne može da lažira tuđe događaje.
- Poruke **ne sadrže** tokene, lozinke ni sadržaj datoteka — samo ID-jeve i metapodatke potrebne potrošaču.
- `user_id` u poruci postavlja izdavač iz proverenog tokena, nikad iz zahteva klijenta.
- U produkciji veza ide preko TLS-a.

### 2.6 Dijagram sekvence — deljenje stavke

```mermaid
sequenceDiagram
    autonumber
    actor K as Korisnik (frontend)
    participant SH as Sharing servis
    participant B as NATS JetStream
    participant N as Notifications servis
    participant A as Analytics servis

    K->>SH: POST deljenje (item_id, primalac)
    SH->>SH: provera vlasništva, upis veze CAN_ACCESS
    SH->>B: publish sharing.item.shared (Nats-Msg-Id = event_id)
    B-->>SH: potvrda prijema
    SH-->>K: 201 (korisnik ne čeka obaveštenje)
    par isporuka pretplatnicima
        B->>N: ITEM_SHARED
        N->>N: upis SHARED_WITH_YOU u notifications_by_user
        N-->>B: ack
    and
        B->>A: ITEM_SHARED
        A->>A: upis u events, shared_with_me_count + 1
        A-->>B: ack
    end
    Note over B,A: ako je Analytics ugašen, poruka čeka u stream-u<br/>i isporučuje se kada se servis vrati
```

### 2.7 Poznata ograničenja

- Događaj se objavljuje **posle** uspešnog upisa u bazu. Ako NATS u tom trenutku nije dostupan, izdavač pokušava ponovo nekoliko puta i loguje grešku. Potpuno rešenje je *transactional outbox* (događaj se upisuje u bazu zajedno sa podacima, a poseban proces ga šalje); predviđeno je kao unapređenje. Isti princip (zabeleži u bazu, obradi kasnije) već se koristi za usklađivanje zauzeća skladišta (`storage_sync_pending`).
- Podaci u Notifications i Analytics su **konačno konzistentni** (*eventual consistency*): mogu kasniti nekoliko trenutaka za Files i Sharing servisom.