# Zaštita podataka na klijentu

Posle prijave aplikacija čuva token i vreme njegovog isteka. Ti podaci su u pregledaču šifrovani, pa se ne mogu pročitati ni neprimetno izmeniti.

## Gde se čuvaju

Šifrovani podaci su u `sessionStorage`, a ključ za šifrovanje u IndexedDB. Dešifrovani token postoji samo u memoriji dok je stranica otvorena.

`sessionStorage` važi za jednu karticu. Kada se kartica zatvori, korisnik više nije prijavljen.

## Kako se šifruju

Koristi se Web Crypto API i algoritam AES-GCM sa ključem od 256 bita. Pri svakoj prijavi pravi se novi ključ. Pregledač ne dozvoljava da se ključ pročita ili kopira, već samo da se koristi.

AES-GCM šifruje podatke i ujedno proverava da li su izmenjeni. Ako neko promeni makar jedan znak, dešifrovanje ne uspeva.

Token i vreme isteka šifruju se zajedno, pa niko ne može da produži trajanje prijave.

## Pri otvaranju aplikacije

Aplikacija pročita podatke i pokuša da ih dešifruje. Ako ne uspe, briše ih i korisnik mora ponovo da se prijavi, uz poruku da su podaci oštećeni ili izmenjeni.

Pri odjavi se brišu i podaci i ključ. Ako se kartica zatvori bez odjave, stari ključ se briše posle 24 sata, pri sledećem otvaranju aplikacije.

## Od čega štiti

Neko ko pregleda skladište pregledača vidi samo šifrovan tekst. Ako ga kopira na drugi računar, ne može da ga iskoristi, jer tamo nema ključa.

## Od čega ne štiti

Ako bi se na samoj stranici izvršio zlonameran skript (XSS), mogao bi da koristi ključ kao i aplikacija. Od toga nas štite druge mere, opisane u `docs/zastita-od-xss-i-injection.md`.

Server i dalje proverava svaki token. Zaštita na klijentu je samo dodatni sloj.
