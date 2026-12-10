# Zaštita podataka na klijentu

Klijentska aplikacija posle prijave čuva podatke o sesiji (pristupni token i vreme njegovog isteka). Ti podaci se u pregledaču ne čuvaju u čitljivom obliku, već šifrovani, uz proveru integriteta.

## 1. Šta se i gde čuva

| Podatak | Gde | Oblik |
|---|---|---|
| Pristupni token (JWT) i vreme isteka | `sessionStorage`, ključ `session` | šifrovano: `{ "id", "iv", "data" }` (base64) |
| Ključ za šifrovanje | IndexedDB, baza `drive-reference-session`, skladište `keys` | `CryptoKey` koji se ne može izvesti (non-extractable) |
| Dešifrovani token | samo u memoriji aplikacije (`utils/auth.js`) | nestaje zatvaranjem ili osvežavanjem stranice |

`sessionStorage` važi samo za jednu karticu, pa se u različitim karticama može biti prijavljen različitim nalozima. Zatvaranjem kartice sesija nestaje.

## 2. Šifrovanje i provera integriteta

- Koristi se **Web Crypto API** (`crypto.subtle`) i algoritam **AES-GCM** sa ključem od 256 bita.
- Pri svakoj prijavi generiše se **novi ključ** sa oznakom `extractable: false`: pregledač ne dozvoljava da se ključ pročita ili izveze, čak ni iz koda aplikacije – može se samo koristiti za šifrovanje i dešifrovanje.
- Token i vreme isteka šifruju se **zajedno**, pa se vreme isteka ne može izmeniti odvojeno.
- Za svako šifrovanje koristi se nasumičan inicijalizacioni vektor (`iv`, 96 bita).
- AES-GCM uz šifrovane podatke proizvodi **oznaku autentičnosti** (128 bita). Uz nju se kao dodatni podaci (`additionalData`) proverava i `id` sesije. Ako se promeni bilo koji bajt u `data`, `iv` ili `id`, dešifrovanje ne uspeva.

## 3. Šta se dešava pri učitavanju aplikacije

1. Pre prvog prikaza (`main.jsx`) aplikacija čita zapis iz `sessionStorage`, pronalazi ključ u IndexedDB i dešifruje sesiju.
2. Ako zapis ne postoji – korisnik nije prijavljen.
3. Ako zapis ne može da se pročita, ključ ne postoji ili provera integriteta ne uspe – zapis i ključ se brišu, a korisnik se preusmerava na prijavu sa porukom „Podaci o sesiji su oštećeni ili izmenjeni. Prijavite se ponovo.“
4. Ako je vreme isteka prošlo, sesija se briše kao i ranije.

Pri odjavi brišu se i zapis i ključ. Ključevi zaostali posle zatvaranja kartice bez odjave brišu se pri sledećem pokretanju aplikacije, kada su stariji od 24 sata. Stari nešifrovani zapisi (`access_token`, `access_token_expires_at`) brišu se pri pokretanju, pa se posle ove izmene treba ponovo prijaviti.

## 4. Od čega ova zaštita štiti

- **Čitanje tokena iz skladišta** – u alatima za programere, iz profila pregledača na disku ili preko dodatka koji čita skladište vidi se samo šifrovan zapis. Ključ se ne može izvesti, pa se zapis ne može dešifrovati van aplikacije.
- **Kopiranje sesije** – šifrovan zapis prenet u drugi pregledač ili na drugi računar je neupotrebljiv, jer tamo ne postoji ključ.
- **Izmena podataka** – ručno izmenjen ili oštećen zapis (npr. produženo vreme isteka) otkriva se proverom integriteta i sesija se poništava.

## 5. Ograničenja

- Zlonamerni skript koji se izvrši **na samoj stranici aplikacije** (XSS) može da koristi ključ na isti način kao i aplikacija. Šifrovanje na klijentu ne može da spreči takav napad; protiv njega služe druge mere: React automatski escape-uje prikazane podatke, Gateway šalje bezbednosna zaglavlja, token kratko traje (`JWT_EXPIRE_MINUTES`) i server ga poništava pri odjavi i promeni lozinke.
- Server i dalje proverava svaki token (potpis, rok, poništenje). Zaštita na klijentu je dodatni sloj, a ne zamena za proveru na serveru.
- Web Crypto API radi samo u bezbednom kontekstu: na `https://` adresama i na `localhost`.
