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
| Files | Users | `POST /internal/users/{user_id}/storage/reserve` | rezervacija prostora pre otpremanja | `X-Internal-Api-Key` |
| Files | Users | `POST /internal/users/{user_id}/storage/release` | oslobađanje prostora | `X-Internal-Api-Key` |
| Files | RustFS | S3 API (`put_object`, `remove_object`) | čuvanje sadržaja datoteka | access/secret ključ |
| Sharing *(planirano)* | Files | provera vlasništva stavke | samo vlasnik može da deli | `X-Internal-Api-Key` |
| Files *(planirano)* | Sharing | provera prava pristupa deljenoj stavci | pristup tuđim datotekama | `X-Internal-Api-Key` |

```mermaid
flowchart LR
    FE[Frontend] -->|JWT| U[Users servis]
    FE -->|JWT| F[Files servis]
    FE -->|JWT| N[Notifications servis]
    F -->|GET /users/me| U
    N -->|GET /users/me| U
    F -->|reserve / release<br/>X-Internal-Api-Key| U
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
| greška mreže / timeout | `503` |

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
- Greška se samo **loguje** (*best effort*), jer je glavna operacija već završena ili poništena. Poznato ograničenje: ako Users tada ne radi, zauzeće ostaje veće od stvarnog. Rešenje je predviđeno u asinhronom delu (odeljak 2).

### 1.3 Vreme čekanja i otkazi

- **Timeout:** `USERS_SERVICE_TIMEOUT_SECONDS=3`. Bez ograničenja bi spor Users servis zauzeo sve radne niti Files servisa.
- **Fail closed:** ako Users ne odgovara, zahtev se **odbija** (`503`), a ne propušta bez provere tokena. Bezbednost je važnija od dostupnosti.
- **Bez automatskog ponavljanja za `reserve`:** operacija nije idempotentna — ponovni poziv posle timeout-a mogao bi da rezerviše prostor dva puta.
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

## 2. Asinhrona komunikacija

*Biće dopunjeno u zadatku 7.3.2.*