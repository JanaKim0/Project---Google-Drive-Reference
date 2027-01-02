# Bezbednosno logovanje

Svaki servis i Gateway beleže događaje važne za bezbednost sistema. Tako možemo da otkrijemo i istražimo pokušaje napada.

## Gde se nalaze logovi

Događaji se upisuju u `/logs/security.log` u kontejneru. Svaki servis i Gateway ima svoj volume, pa logovi ostaju sačuvani i kada se kontejner ponovo napravi. Događaji servisa se vide i komandom `docker compose logs`.

Gateway ima i `/logs/error.log`. U njemu piše zašto veza sa servisom nije uspela.

Važne radnje, na primer akcije administratora, i dalje se čuvaju i u kolekciji `audit_log`.

## Izgled zapisa

Jedan događaj je jedan red u JSON formatu:

```json
{"time": "2027-01-02T11:21:18.120+00:00", "service": "users", "event": "LOGIN_FAILED", "user_id": "6b38ddabdc3fc344cee9cbe3", "ip": "172.20.0.1", "method": "POST", "path": "/login", "reason": "WRONG_PASSWORD"}
```

`user_id` postoji samo ako je korisnik poznat. Files i Notifications prosleđuju IP adresu klijenta Users servisu, pa se i tamo vidi prava adresa.

## Šta se beleži

| Događaj | Kada nastaje |
|---|---|
| `VALIDATION_FAILED` | podaci nisu ispravni, tip datoteke nije dozvoljen ili je datoteka prevelika |
| `LOGIN_OTP_SENT` | lozinka je ispravna i kod je poslat |
| `LOGIN_OTP`, `LOGIN_MAGIC_LINK` | uspešna prijava |
| `LOGIN_FAILED` | neuspešna prijava, razlog je u polju `reason` |
| `ACCESS_DENIED` | nema tokena, korisnik nije administrator, stavka je tuđa ili interni ključ nije ispravan |
| `INVALID_TOKEN` | token ili link je istekao, izmenjen, poništen ili ne postoji |
| `UNEXPECTED_STATE_CHANGE` | sadržaj datoteke je izmenjen ili nedostaje, ili bi zauzeće postalo negativno |
| `ADMIN_...`, `QUOTA_REQUEST_...` | aktivnosti administratora |
| `RATE_LIMIT_EXCEEDED` | prekoračen je broj zahteva |
| `TLS_CONNECTION_FAILED` | TLS veza između servisa nije uspela |

Gateway beleži i `INTERNAL_PATH_BLOCKED`, `METHOD_NOT_ALLOWED` i `UPSTREAM_CONNECTION_FAILED`.

Kod tuđe stavke korisnik dobija `404`, kao da stavka ne postoji. Samo se u logu vidi da je pokušao da pristupi tuđim podacima.

## Šta se ne beleži

U `security.log` se ne upisuju lozinke, kodovi, tokeni, imejl adrese ni vrednosti koje je korisnik uneo. Kod neuspešne validacije beleže se samo nazivi polja.

## Provera

```
docker compose exec users-service tail -n 20 /logs/security.log
docker compose exec files-service tail -n 20 /logs/security.log
docker compose exec gateway tail -n 20 /logs/security.log
```

Neuspešna TLS veza može da se izazove pristupom servisu bez našeg sertifikata:

```
curl -k https://localhost:8001/health
```

U logu Users servisa pojavljuje se `TLS_CONNECTION_FAILED`.