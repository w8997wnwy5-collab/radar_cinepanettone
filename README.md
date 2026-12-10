# Radar Cinepanettone

Radar dei vestiti in stile cinepanettone — Cortina, *Vacanze di Natale* '83 — in vendita
nei negozi svizzeri, con una vetrina pubblicata su GitHub Pages.

**Vetrina:** https://w8997wnwy5-collab.github.io/radar_cinepanettone/ (attiva dopo il passo 1 di
[Prima attivazione](#prima-attivazione))

Due volte al giorno il radar legge i cataloghi di tre negozi svizzeri di vintage e
d'usato, tiene solo i pezzi in stile, assegna un punteggio da 0 a 100 e aggiorna la
pagina. Per Ricardo, tutti.ch, anibis.ch, marko ed eBay prepara le ricerche pronte, da
aprire con un tocco. Non c'è niente da fare a mano.

**Cosa cerca**

> Pellicce e montoni, tutine da sci anni '80 (Colmar, Ellesse, Fila, Jet Set), Moon Boot,
> il piumino Moncler da paninaro, maglioni norvegesi con le renne, paillettes e velluto
> per il cenone, occhiali Vuarnet e Carrera a specchio.

---

## Cosa vedi nella pagina

**Vetrina** — i pezzi in vendita oggi, dal più cinepanettone al meno. Ogni scheda porta
la foto, il look, il prezzo in franchi (barrato il prezzo pieno se è scontato), marca,
taglia, negozio, il punteggio e la riga **Perché:**, cioè le parole che l'hanno fatto
entrare. Se un pezzo ti sembra fuori posto, quella riga dice esattamente perché è lì.

| Pulsante | Cosa fa |
|---|---|
| Apri ↗ | la scheda del pezzo nel negozio (e lo segna come già visto) |
| ☆ | lo salva: resta in «Solo salvati» anche dopo che il negozio l'ha venduto |
| ✓ | lo segna come già visto, o lo toglie dai visti |

Filtri: look, livello, ricerca libera (marca, colore, parola), donna / uomo, taglia,
prezzo massimo, negozio, «solo arrivi recenti», «nascondi già visti», «solo salvati».
Ordine per punteggio, per data d'arrivo o per prezzo. Il badge **Nuovo** segna i pezzi
arrivati negli ultimi 3 giorni. Sul telefono i filtri secondari stanno dietro il
pulsante «Filtri».

Salvati, già visti e filtri preferiti restano nel tuo browser (`localStorage`): niente
account, niente tracciamento.

**Cerca su Ricardo & co.** — per ogni look le ricerche già scritte (in tedesco, francese
e italiano), con un pulsante per marketplace, più un campo per una ricerca tua. Ricardo,
eBay.ch e Galaxus si aprono direttamente sui risultati. tutti.ch, anibis.ch e marko usano
indirizzi di ricerca cifrati che non si possono comporre da fuori: il pulsante copia le
parole negli appunti e apre il sito, tu incolli nella ricerca.

**Controllo** — com'è andato l'ultimo giro su ogni negozio (letti, disponibili, in
vetrina, richieste), perché i marketplace sono solo link, come nasce il punteggio e
quanti pezzi sono arrivati e usciti negli ultimi giorni.

---

## Dove cerca

### Negozi letti in automatico

| Negozio | Dove | Cosa ha | Come lo legge |
|---|---|---|---|
| [Zuerich Vintage](https://www.zuerichvintage.ch) | Zurigo | ~1'100 pezzi vintage anni '70-'90: qui stanno le tute da sci Colmar, Ellesse e Sergio Tacchini | catalogo Shopify pubblico, 5 richieste |
| [REAWAKE](https://www.reawake.ch) | Zurigo, Berna, Basilea | usato di lusso: Moncler, Chanel, Valentino, Hermès | collezione Shopify «available», ~1'200 pezzi, 5 richieste |
| [LUXURYLOVE](https://luxurylove.ch) | online | usato di marca: Moncler, Bogner, Jet Set, pellicce | 8 categorie PrestaShop, ~12 richieste |

Il radar si comporta da ospite educato: un nome onesto nell'intestazione delle richieste,
una richiesta al secondo per negozio, al massimo 40 per giro, e solo pagine che il
`robots.txt` del negozio consente. LUXURYLOVE, per esempio, vieta ai programmi la sua
ricerca interna: il radar legge le categorie, che sono permesse, e lascia stare la
ricerca.

Ogni giro rilegge i cataloghi interi: un pezzo venduto sparisce dalla vetrina al giro
dopo. Un negozio che non risponde non svuota la vetrina: i suoi pezzi restano quelli
dell'ultima lettura riuscita e la scheda Controllo lo segna in rosso.

### Marketplace: solo ricerche pronte

I posti dove si trova di più (Ricardo, tutti.ch, anibis.ch, marko) rispondono alle
richieste automatiche con il blocco anti-bot di Cloudflare, verificato il 10/12/2026:

- **Ricardo**: captcha sulle pagine di ricerca, anche quelle che il suo `robots.txt` consente;
- **tutti.ch** e **anibis.ch**: `403` su tutto, perfino sul `robots.txt`;
- **marko**: pagina di verifica «Just a moment...» su tutto il sito.

Un blocco esplicito non lo aggiriamo. Nel browser di una persona quelle ricerche
funzionano normalmente, ed è lì che la seconda scheda le apre.

Gli altri esclusi: **Manor** vieta le ricerche ai programmi nel suo `robots.txt`.
**eBay.ch** si potrebbe leggere con l'API ufficiale di eBay, che richiede una chiave
sviluppatore: per ora è una ricerca pronta, filtrata sugli oggetti in Svizzera e ordinata
dai più recenti. **Galaxus** vende solo articoli nuovi: compare solo per il look «festa a
tema».

---

## Come funziona

```
config/*.yaml  ->  fetch   ->  classify   ->  store       ->  render  ->  docs/
  (negozi,         (cataloghi   (look e       (vetrina,        (pagina
   look)            Shopify e    punteggio)    date, giorni)    e dati)
                    PrestaShop)
```

### Il punteggio (0-100)

Ogni pezzo somma quattro contributi, tutti dichiarati in `config/look.yaml`:

1. **Look** (fino a 50) — quanto somiglia a uno degli otto look: *Pellicce e montoni*,
   *Tuta da sci anni '80*, *Moon Boot e doposci*, *Piumino da paninaro*, *Maglione di
   Natale e dolcevita*, *Il cenone*, *Occhiali a specchio e accessori*. L'ottavo,
   *Costume per la festa a tema*, vive solo nelle ricerche pronte.
2. **Epoca** (fino a 20) — anni '80, vintage, retro. È l'unico segnale che il radar cerca
   anche nella descrizione del negozio, e gli anni («1983») valgono solo nel titolo:
   altrimenti «Lagerfeld, arrivato da Chanel nel 1983» renderebbe anni '80 tutto Chanel.
3. **Marche** (fino a 15) — Moncler, Jet Set, Colmar, Ellesse, Fila, Bogner, Fiorucci,
   Vuarnet, Carrera, Escada, Moschino, Versace... Si sommano al look: un Moncler vale come
   piumino e come marca simbolo.
4. **Colori** (fino a 12) — fluo, fucsia, turchese, metallizzato, leopardo, lucido.

Le **penalità** tolgono punti all'estate (costumi, sandali, shorts, «Sommer»). Le
**esclusioni** tengono fuori quello che non si indossa: arredamento, bambini, gioielli,
borse.

Il risultato diventa un livello: **Cortina doc** da 70 punti, **Ci sta** da 50,
**Da valutare** da 35. Sotto 35 il pezzo non entra; senza un look riconosciuto nemmeno,
qualunque sia il resto: il radar cerca uno stile preciso, non tutto il vintage.

Il primo giro sui cataloghi veri (10/12/2026) ha tenuto 61 pezzi su circa 2'900 in
vendita: in cima le tute da sci Sergio Tacchini, Ellesse e Colmar di Zuerich Vintage
(82-87 punti), la tuta Jet Set di LUXURYLOVE (75) e i piumini Moncler (65).

---

## Uso quotidiano

Non serve fare niente: il giro parte alle **06:17** e alle **17:43** ora svizzera
(07:17 e 18:43 con l'ora legale), aggiorna la vetrina, la committa in `data/` e
ripubblica la pagina. Gli orari di GitHub Actions possono slittare anche di qualche ora:
per una vetrina di vestiti non cambia nulla.

Il giro parte anche a ogni modifica di `config/` o del codice, così una correzione ai
look si vede subito. Per lanciarlo a mano: *Actions → Radar Cinepanettone - giro dei
negozi → Run workflow*.

### In locale

```bash
pip install -r requirements.txt

python -m cinepanettone update        # legge i negozi e rigenera tutto
python -m cinepanettone serve         # pagina su http://localhost:8000
```

> Apri la pagina con `serve`, non con doppio clic sul file: da `file://` il browser
> blocca la lettura di `docs/data/capi.json`.

Altri comandi:

```bash
python -m cinepanettone validate      # controlla config/fonti.yaml e config/look.yaml
python -m cinepanettone stats         # i numeri della vetrina in JSON
python -m cinepanettone render        # riapplica look.yaml all'archivio, senza rete
python -m cinepanettone update --only reawake --dry-run -v    # prova un negozio, non scrive nulla
python -m cinepanettone update --fixtures ./cataloghi         # giro offline: legge <id>.json
python -m pytest                      # i test, tutti senza rete
```

---

## Tararlo sui tuoi gusti

Tutto si cambia nello YAML, senza toccare il codice. Dopo la modifica, `python -m
cinepanettone validate` e poi il giro (anche quello automatico, che parte da solo al push).

### Look, parole e soglie

In `config/look.yaml` ogni look ha le sue parole con i punti. Maiuscole, accenti e
trattini non contano («Après-Ski» e «apres ski» sono la stessa cosa), e l'asterisco
allarga la parola:

| Scrivi | Trova |
|---|---|
| `pelliccia` | solo la parola intera |
| `norweger*` | le parole che iniziano così: Norwegerpullover |
| `*pelz*` | le parole che lo contengono: Pelzmantel, Kunstpelz, Fuchspelzkragen |
| `russenm*tze` | `*` vale qualsiasi lettera, anche nessuna: Russenmütze, Russenmuetze |

Attenzione agli asterischi troppo larghi: `fuchs*` (volpe) prenderebbe anche «fuchsia», e
`*fell*` anche il modello Moncler «Fellberg». Nel file ci sono già, con un commento.

Troppi pezzi «Da valutare» che non ti interessano? Alza `soglie.min_score`. Un pezzo
che non dovrebbe esserci? La riga **Perché:** della scheda dice quale parola l'ha fatto
entrare: abbassa quei punti o aggiungi una parola a `escludi`.

Le ricerche pronte della seconda scheda sono la lista `ricerche` di ogni look.

### Aggiungere un negozio

Se il negozio è su **Shopify** bastano cinque righe. Per capirlo, apri nel browser
`https://www.negozio.ch/products.json`: se vedi un elenco che inizia con `{"products":`,
si può. Controlla anche che `https://www.negozio.ch/robots.txt` non vieti `/products`.

```yaml
# config/fonti.yaml, sotto negozi:
  - id: nuovo_negozio          # minuscole, cifre e _
    nome: Nuovo Negozio
    dove: Lugano
    tipo: shopify
    url: https://www.nuovonegozio.ch
    # facoltativi:
    # collezione: available    # legge solo una collezione invece del catalogo intero
    # genere_predefinito: donna
    # marca_da: titolo         # titolo | descrizione | vendor (predefinito)
```

Poi prova il negozio da solo: `python -m cinepanettone update --only nuovo_negozio
--dry-run -v`. I negozi **PrestaShop** si leggono per categorie: guarda LUXURYLOVE in
`config/fonti.yaml`.

### Aggiungere un marketplace

Sotto `marketplace:` in `config/fonti.yaml`, con `cerca:` se il sito ha un indirizzo di
ricerca con le parole dentro (`{q}` diventa la ricerca), altrimenti con `apri:` e la
home: la pagina copierà le parole e aprirà il sito.

---

## Struttura

```
config/
  fonti.yaml        negozi letti in automatico, marketplace, regole di cortesia
  look.yaml         look, parole e punti, marche, colori, penalità, esclusioni, soglie
cinepanettone/
  fetch.py          lettura dei cataloghi Shopify e PrestaShop, taglie, marche, generi
  classify.py       look e punteggio
  store.py          archivio in data/capi.json: vetrina, prime apparizioni, giorni
  render.py         dati e pagina per GitHub Pages
  cli.py            comandi
  templates/
    dashboard.html  la pagina (HTML+CSS+JS in un file, nessuna dipendenza esterna)
data/
  capi.json         archivio versionato in git: il diff mostra cosa entra e cosa esce
docs/               quello che viene pubblicato su GitHub Pages
  index.html        la pagina
  data/capi.json    i dati che legge
tests/              test della pipeline, completamente offline
  fixtures/         piccoli cataloghi finti nei formati dei tre negozi
```

---

## Prima attivazione

1. **Abilita GitHub Pages**: *Settings → Pages → Source: «GitHub Actions»*. Si fa una
   volta sola. Il workflow prova ad abilitarlo da solo, ma di norma il token di Actions
   non ha il permesso di creare il sito. Finché non lo fai il giro resta verde, la
   vetrina nel repository si aggiorna lo stesso e il riepilogo mostra una nota che
   ricorda il passaggio.
2. **Primo giro**: *Actions → Radar Cinepanettone - giro dei negozi → Run workflow*, per
   non aspettare l'orario. Da lì in poi la vetrina vive su
   https://w8997wnwy5-collab.github.io/radar_cinepanettone/.
3. Il riepilogo di ogni giro elenca i negozi che non hanno risposto.

---

## Note

- **Prezzi e disponibilità** li conferma il negozio: la vetrina ha al massimo qualche
  ora, e un pezzo unico può essere venduto nel frattempo.
- **Server di GitHub**: i tre negozi sono stati verificati da un server nel cloud. Se uno
  di loro iniziasse a bloccare anche i server di GitHub, la scheda Controllo lo segna in
  rosso con il motivo e i suoi pezzi restano quelli dell'ultima lettura riuscita.
- **Foto**: arrivano direttamente dai negozi (Shopify le ridimensiona a 480 pixel), la
  pagina non ne conserva copie.
- **Privacy**: nessun account, nessun tracciamento. La pagina è HTML statico; salvati,
  già visti e filtri restano nel browser di chi la apre.
