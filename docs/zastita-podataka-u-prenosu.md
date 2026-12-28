# Zaštita podataka u prenosu

Svi podaci između klijentske aplikacije, Gateway-a i servisa putuju preko HTTPS-a. Zato niko na mreži ne može da pročita ni izmeni lozinke, tokene i datoteke.

## Klijent i Gateway

Klijentska aplikacija šalje zahteve samo na `https://localhost:8000`. Ako neko pošalje zahtev preko `http://`, Gateway ga preusmerava na `https://`.

Dozvoljeni su samo TLS 1.2 i TLS 1.3, jer starije verzije nisu bezbedne. Gateway šalje i zaglavlje HSTS, koje pregledaču govori da ubuduće koristi samo HTTPS.

## Sertifikat Gateway-a

Gateway koristi samopotpisani sertifikat. Pravi ga skripta `gateway/generate-cert.sh` pri prvom pokretanju, a važi godinu dana. Čuva se u volume-u `gateway-certs`, a ne u git-u.

Pregledač ne veruje samopotpisanom sertifikatu. Zato pre prvog korišćenja treba otvoriti `https://localhost:8000/health` i prihvatiti upozorenje.

Ako treba napraviti novi sertifikat, treba zaustaviti sistem, obrisati volume `gdrive_gateway-certs` i ponovo pokrenuti sistem.

## Osetljivi podaci

Lozinke, kodovi i tokeni se nikada ne šalju u URL-u, jer se URL čuva u logovima i istoriji pregledača. Šalju se u telu `POST` zahteva, a token za prijavu u zaglavlju `Authorization`. `GET` zahtevi služe samo za čitanje.

U linkovima iz imejlova token je iza znaka `#`. Taj deo adrese pregledač ne šalje serveru. Stranica pročita token, ukloni ga iz adrese i pošalje u telu `POST` zahteva.

Gateway dozvoljava samo metode `GET`, `HEAD`, `POST`, `PATCH` i `OPTIONS`. Ostale odbija sa `405`. U odgovore dodaje `Cache-Control: no-store`, da pregledač ne bi čuvao osetljive podatke.

## Sertifikati servisa

Servisi imaju svoje sertifikate, da bi mogli da potvrde identitet jedni drugima. Izdaje ih naš interni sertifikacioni autoritet (CA), a servisi veruju samo sertifikatima koje je on potpisao.

Sertifikate pravi kontejner `certs`. Pokreće se pre servisa, napravi sertifikate i ugasi se. Sertifikat CA važi 10 godina, a sertifikati servisa godinu dana.

Svaki servis ima pristup samo svom privatnom ključu. Ključ CA je odvojen i nijedan servis ne može da ga pročita. Zato provaljen servis ne može da napravi lažan sertifikat.

Pri svakom `docker compose up` proverava se da li su sertifikati ispravni. Novi se prave ako sertifikat nedostaje ili ističe za manje od 30 dana. Posle toga treba pokrenuti `docker compose restart`, jer servis čita sertifikat samo pri pokretanju.

## HTTPS između servisa

Servisi rade samo preko HTTPS-a i proveravaju sertifikate u oba smera. To se zove mTLS.

Kada Files poziva Users servis, Files proverava da li je to stvarno Users, a Users proverava da li pozivalac ima sertifikat našeg CA. Ako provera ne uspe, veza se prekida.

Isto važi kada Notifications poziva Users servis i kada Gateway poziva bilo koji servis. Zato servisu ne može da se pristupi mimo Gateway-a, čak ni ako je njegov port otvoren.

Sertifikat potvrđuje koji servis šalje zahtev, a ne koji korisnik. Zato se JWT token i `X-Internal-Api-Key` i dalje proveravaju.

## Provera

```
curl -k https://localhost:8000/api/files/health
```

Odgovor sadrži `"users_service":"ok"`. To znači da rade veze od Gateway-a do Files servisa i od Files do Users servisa.

```
curl -k https://localhost:8001/health
```

Ova komanda ne uspeva, jer `curl` nema naš sertifikat.
