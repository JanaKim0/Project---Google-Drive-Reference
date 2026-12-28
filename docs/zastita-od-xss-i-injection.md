# Zaštita od XSS i injection napada

Kod ovih napada korisnik umesto običnog podatka pošalje kod i pokuša da ga sistem izvrši. Zato podatke korisnika proveravamo pri unosu, u baze ih šaljemo odvojeno od upita, a na stranici ih prikazujemo samo kao tekst.

## Provera unosa

Za svako polje je određeno koji su znakovi dozvoljeni i kolika je najveća dužina. Nepoznata polja se odbijaju. Provera postoji i na klijentu, ali je važna ona na serveru, jer se klijent može zaobići. Pravila su u `docs/api.md`.

## Injection

MongoDB: svako polje ima svoj tip. Ako neko umesto lozinke pošalje `{"$ne": ""}`, server odbija zahtev, jer očekuje tekst.

Cassandra: koriste se pripremljeni upiti (prepared statements). Podatak korisnika se šalje odvojeno i nikada nije deo teksta upita.

Imejlovi: šalju se kao običan tekst. Ime i adresa se proveravaju, pa se ne može dodati novi red u zaglavlje.

Logovi: ne upisujemo tekst koji je uneo korisnik, pa niko ne može da napravi lažan red u logu.

Datoteke: u RustFS-u se čuvaju pod nasumičnim nazivom. Naziv koji je zadao korisnik ne koristi se kao putanja.

## XSS

React sve podatke prikazuje kao tekst. Ako neko nazove folder `<script>`, na stranici se vidi taj tekst, ali se ništa ne izvršava. U kodu ne koristimo `dangerouslySetInnerHTML`, `innerHTML` ni `eval`.

Servisi vraćaju samo JSON. Zaglavlje `X-Content-Type-Options: nosniff` ne dozvoljava pregledaču da odgovor protumači kao HTML.

## Content Security Policy

CSP je zaglavlje koje pregledaču govori šta stranica sme da učita. To je dodatna zaštita, ako bi neki skript ipak dospeo na stranicu.

Podešen je u `frontend/nginx.conf`:

- skriptovi, stilovi i slike se učitavaju samo sa naše adrese
- skript upisan direktno u HTML se ne izvršava
- zahtevi se šalju samo našoj aplikaciji i Gateway-u, pa skript ne može da pošalje token na drugi server
- stranica ne može da se otvori unutar tuđeg sajta (zaštita od clickjacking-a)

Gateway u svojim odgovorima zabranjuje učitavanje bilo čega, jer vraća samo podatke.

CSP važi za aplikaciju u Docker-u. Razvojni server (`npm run dev`) ga ne šalje.
