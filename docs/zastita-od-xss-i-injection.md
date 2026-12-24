# Zaštita od XSS i injection napada

Zaštita je slojevita: ulazni podaci se proveravaju (validacija), u baze ulaze samo kao podaci (nikada kao deo upita), na stranici se prikazuju samo kao tekst (enkodovanje izlaza), a pregledač zaglavljem Content-Security-Policy ne dozvoljava izvršavanje koda koji nije deo aplikacije.

## 1. Validacija ulaza

Pravila za sva polja (whitelist, dužine, numerički opsezi, zabranjeni nevidljivi znakovi) opisana su u `docs/api.md`, odeljak 1.4. Provera na serveru je uvek merodavna, a ista pravila se proveravaju i na klijentu pre slanja.

## 2. Injection

| Vrsta | Zaštita |
|---|---|
| NoSQL (MongoDB) | Telo svakog zahteva je Pydantic šema sa `extra="forbid"` i tipiziranim poljima. Vrednosti u upite ulaze kao tekst ili ceo broj, pa se operator poput `{"$ne": ""}` ne može podmetnuti umesto vrednosti (422). Identifikatori se pretvaraju u `ObjectId`, a polja za sortiranje se biraju iz fiksnog skupa. |
| CQL (Cassandra) | Svi upiti koriste pripremljene izraze (prepared statements) sa parametrima `?`; korisnički podaci se nikada ne spajaju u tekst upita. |
| Zaglavlja imejla | Imejlovi su običan tekst (`EmailMessage.set_content`); ime i imejl primaoca prolaze whitelist validaciju, pa se novi red ne može podmetnuti u zaglavlje. |
| Log injection | U log se upisuju samo identifikatori iz baze, HTTP statusi i greške sistema, a ne tekst koji unosi korisnik. |
| Putanje u object store-u | Ključ datoteke je `<id vlasnika>/<nasumičan UUID>`; naziv datoteke koji zadaje korisnik se ne koristi kao putanja. |

## 3. Enkodovanje izlaza (XSS)

- Svi podaci koje unosi korisnik (ime, nazivi foldera i datoteka, putanja, notifikacije, imejlovi u administraciji, poruke o grešci sa servera) prikazuju se u JSX-u kao tekst. React ih automatski enkoduje (`<` postaje `&lt;` itd.), pa se nikada ne tumače kao HTML.
- U aplikaciji se ne koriste `dangerouslySetInnerHTML`, `innerHTML`, `eval` ni linkovi (`href`) sastavljeni od korisničkih podataka.
- Servisi odgovaraju isključivo JSON-om (`application/json`), a zaglavlje `X-Content-Type-Options: nosniff` sprečava da pregledač odgovor protumači kao HTML ili skript.
- Imejlovi se šalju kao običan tekst, ne kao HTML.

## 4. Content Security Policy

### Klijentska aplikacija (`frontend/nginx.conf`)

```
default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self';
connect-src 'self' <adresa Gateway-a>; object-src 'none'; base-uri 'self'; form-action 'self';
frame-ancestors 'none'
```

| Direktiva | Značenje |
|---|---|
| `script-src 'self'` | izvršavaju se samo skript fajlovi same aplikacije; inline skriptovi (`<script>…</script>`, `onerror="…"`, `javascript:` linkovi) i `eval` se blokiraju |
| `style-src 'self'`, `img-src 'self'`, `font-src 'self'` | stilovi, slike i fontovi samo sa sopstvene adrese |
| `connect-src 'self' <Gateway>` | `fetch` sme da šalje zahteve samo aplikaciji i API Gateway-u – čak i ako bi se tuđi skript izvršio, ne bi mogao da pošalje token na drugi server |
| `object-src 'none'` | zabranjeni dodaci (`<object>`, `<embed>`) |
| `base-uri 'self'`, `form-action 'self'` | ne može se podmetnuti `<base>` niti forma koja šalje podatke na drugu adresu |
| `frame-ancestors 'none'` | stranica se ne može ugraditi u tuđi sajt (clickjacking); isto važi i `X-Frame-Options: DENY` |

Adresa Gateway-a nije zakucana: pri izgradnji image-a uzima se iz `VITE_API_URL` (ista vrednost koju koristi aplikacija) i upisuje u `nginx.conf` preko šablona (`/etc/nginx/templates/`).

React postavlja `style={{…}}` preko JavaScript-a (CSSOM), a ne kao `style` atribut u HTML-u, pa mu `style-src 'self'` ne smeta; Vite pri izgradnji ceo CSS izdvaja u fajlove.

Zaglavlje važi za aplikaciju koju služi nginx (Docker). Razvojni server (`npm run dev`) ga ne šalje.

### API Gateway (`gateway/nginx.conf`)

```
default-src 'none'; frame-ancestors 'none'
```

Ako se odgovor API-ja otvori direktno u pregledaču, u njemu se ništa ne izvršava i ne učitava. Na `fetch` zahteve aplikacije (CORS) ovo ne utiče.

## 5. Pravila za dalji razvoj

- Korisničke podatke prikazivati samo kao tekst u JSX-u; ne koristiti `dangerouslySetInnerHTML` ni `innerHTML`.
- Ne dodavati inline skriptove ni `eval`; ako bude potreban novi spoljni resurs, dodati njegovu adresu u CSP umesto `'unsafe-inline'`.
- Preuzimanje datoteka (kada bude implementirano) vraćati sa `Content-Disposition: attachment` i `X-Content-Type-Options: nosniff`, kako se otpremljen `.html` ili `.svg` ne bi otvorio kao stranica aplikacije.
- Nove upite u Cassandri pisati samo kao pripremljene izraze, a u MongoDB-u prosleđivati samo validirane, tipizirane vrednosti.
