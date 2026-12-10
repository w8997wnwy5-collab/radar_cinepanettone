"""Lettura dei cataloghi dei negozi (Shopify e PrestaShop), con le regole di cortesia.

Ogni negozio si legge per intero a ogni giro: così un pezzo venduto sparisce
dalla vetrina al giro successivo, senza bisogno di controllarlo uno per uno.
Un negozio che non risponde non blocca gli altri e non svuota la vetrina: i
suoi capi restano quelli dell'ultimo giro riuscito (vedi store.merge).
"""

from __future__ import annotations

import html as html_mod
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .models import Capo, SaluteFonte, iso, now_utc

log = logging.getLogger("cinepanettone.fetch")

# Nome generico e onesto: il radar si presenta come programma, non come browser.
UA = "Mozilla/5.0 (compatible; RadarCinepanettone/1.0)"
LARGHEZZA_FOTO = 480
SHOPIFY_PAGINA = 250
PRESTASHOP_PAGINA = 100


class ErroreFonte(Exception):
    """Il negozio non ha dato una risposta utilizzabile."""


# ---------------------------------------------------------------------------
# Rete
# ---------------------------------------------------------------------------

def build_session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=2, backoff_factor=2.0, respect_retry_after_header=True,
                  status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset(["GET"]))
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=8)
    s.mount("https://", adapter)
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json",
        "Accept-Language": "de-CH,de;q=0.9,fr-CH;q=0.8,it-CH;q=0.7",
    })
    return s


class Lettore:
    """Fa le richieste a un singolo negozio rispettando pausa e tetto."""

    def __init__(self, sess: requests.Session, cortesia: dict[str, Any]):
        self.sess = sess
        self.pausa = float(cortesia.get("pausa_secondi", 1.0))
        self.timeout = float(cortesia.get("timeout_secondi", 30))
        self.max_richieste = int(cortesia.get("max_richieste", 40))
        self.richieste = 0

    def json(self, url: str, params: dict[str, Any] | None = None,
             headers: dict[str, str] | None = None) -> Any:
        if self.richieste >= self.max_richieste:
            raise ErroreFonte(f"superato il tetto di {self.max_richieste} richieste per giro")
        if self.richieste:
            time.sleep(self.pausa)
        self.richieste += 1
        try:
            r = self.sess.get(url, params=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroreFonte(f"errore di rete: {e.__class__.__name__}") from e
        if r.status_code != 200:
            if r.status_code in (403, 429, 503) and r.headers.get("cf-mitigated") == "challenge":
                raise ErroreFonte(f"HTTP {r.status_code}: blocco anti-bot (Cloudflare)")
            raise ErroreFonte(f"HTTP {r.status_code}")
        if "json" not in r.headers.get("content-type", ""):
            raise ErroreFonte("il negozio non ha risposto in JSON (catalogo spostato?)")
        try:
            return r.json()
        except ValueError as e:
            raise ErroreFonte("JSON illeggibile") from e


# ---------------------------------------------------------------------------
# Pulizia dei campi
# ---------------------------------------------------------------------------

def testo_pulito(html: str | None, limite: int = 0) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", html_mod.unescape(t)).strip()
    if limite and len(t) > limite:
        t = t[:limite].rsplit(" ", 1)[0] + "…"
    return t


def foto_shopify(src: str | None, larghezza: int = LARGHEZZA_FOTO) -> str:
    """Il CDN di Shopify ridimensiona da sé con ?width=: niente foto da 3 MB in una griglia."""
    if not src:
        return ""
    parti = urlsplit(src if not src.startswith("//") else "https:" + src)
    query = [(k, v) for k, v in parse_qsl(parti.query) if k != "width"]
    query.append(("width", str(larghezza)))
    return urlunsplit((parti.scheme or "https", parti.netloc, parti.path, urlencode(query), ""))


_MAIUSCOLA_OK = {"&", "+", "-", "/"}


def marca_da_titolo(titolo: str) -> str:
    """REAWAKE apre il titolo con la marca in maiuscolo: 'CHRISTIAN DIOR Lady D-Joy...'."""
    parole: list[str] = []
    for p in titolo.split():
        lettere = [c for c in p if c.isalpha()]
        if p in _MAIUSCOLA_OK or (lettere and all(c.isupper() for c in lettere)):
            parole.append(p)
        else:
            break
    while parole and parole[-1] in _MAIUSCOLA_OK:
        parole.pop()
    # Una sola lettera maiuscola ("A", "S") non è una marca.
    if not parole or len("".join(parole)) < 2:
        return ""
    return " ".join(w if w in _MAIUSCOLA_OK else w.capitalize() for w in parole)


_MARCA_VUOTA = {"keine", "keine marke", "ohne", "unbekannt", "no name", "noname", "-", "n/a"}


def marca_da_descrizione(testo: str) -> str:
    """Zuerich Vintage scrive nella scheda 'Marke: Colmar •'."""
    m = re.search(r"\bMarke\s*:\s*([^•◦|\n]+?)\s*(?:[•◦|\n]|$)", testo)
    if not m:
        return ""
    marca = m.group(1).strip(" .,;")
    return "" if marca.lower() in _MARCA_VUOTA or len(marca) > 40 else marca


_TAGLIA = re.compile(
    r"^(?:XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|S/M|M/L|L/XL|XS/S|XL/XXL|one size|onesize|"
    r"\d{2}(?:[.,]5)?(?:/\d{2})?|W\d{2}(?:/L\d{2})?|(?:FR|IT|EU|UK|US|DE|CH)\s?\d{1,2}(?:[.,]5)?)$",
    re.I)
_NOMI_TAGLIA = {"grösse", "grosse", "größe", "groesse", "size", "taglia", "taille", "talla"}


def _pulisci_taglia(t: str) -> str:
    t = re.sub(r"\(.*?\)", "", t or "").strip(" ,;")
    return t if _TAGLIA.match(t) else ""


def taglia_shopify(prod: dict[str, Any], dettagli: str) -> str:
    # 1. un'opzione "Grösse"/"Size" del prodotto, limitata alle varianti disponibili
    for pos, opt in enumerate(prod.get("options") or [], start=1):
        if str(opt.get("name", "")).strip().lower() in _NOMI_TAGLIA:
            valori: list[str] = []
            for v in prod.get("variants") or []:
                val = v.get(f"option{pos}")
                if v.get("available") and val and val not in valori:
                    valori.append(str(val))
            if valori:
                return " / ".join(valori)[:24]
    # 2. "Grösse: M (Men)" nella scheda
    m = re.search(r"\bGr(?:ö|o|oe)(?:ss|ß)e\s*:\s*([^•◦|\n(]+)", dettagli)
    if m and _pulisci_taglia(m.group(1)):
        return _pulisci_taglia(m.group(1))
    # 3. l'ultimo pezzo del titolo: "Skianzug, rot, Ellesse, S/M"
    ultimo = (prod.get("title") or "").rsplit(",", 1)[-1]
    return _pulisci_taglia(ultimo)


_UOMO = {"men", "man", "herren", "herr", "uomo", "homme", "hommes"}
_DONNA = {"women", "woman", "damen", "dame", "donna", "femme", "femmes"}


def genere_shopify(prod: dict[str, Any], predefinito: str = "") -> str:
    tags = {str(t).strip().lower() for t in (prod.get("tags") or [])}
    if "unisex" in tags:
        return "unisex"
    if tags & _UOMO and not tags & _DONNA:
        return "uomo"
    if tags & _DONNA and not tags & _UOMO:
        return "donna"
    if re.search(r"\((?:men|herren)\)", f"{prod.get('title', '')} {prod.get('product_type', '')}", re.I):
        return "uomo"
    return predefinito or ""


_CODICE = re.compile(r"^[A-Za-z]{0,4}\d{3,}$|^(?:FR|IT|EU|UK|US|DE|CH)\d+$")


def etichette_utili(tags: list[str] | str | None) -> list[str]:
    """Via i codici interni dei negozi ('Payout:CHF240', 'X7210', 'W2648'): non dicono nulla dello stile."""
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    fuori: list[str] = []
    for t in tags or []:
        t = str(t).strip()
        if not t or ":" in t or _CODICE.match(t) or t in fuori:
            continue
        fuori.append(t)
    return fuori[:30]


def _prezzo(v: Any) -> float | None:
    try:
        p = float(v)
    except (TypeError, ValueError):
        return None
    return round(p, 2) if p > 0 else None


# ---------------------------------------------------------------------------
# Shopify: /products.json (o /collections/<collezione>/products.json)
# ---------------------------------------------------------------------------

def da_shopify(prod: dict[str, Any], negozio: dict[str, Any]) -> Capo | None:
    """Un prodotto Shopify diventa un Capo; None se non è più acquistabile."""
    varianti = [v for v in (prod.get("variants") or []) if v.get("available")]
    if not varianti:
        return None
    base = negozio["url"].rstrip("/")
    dettagli = testo_pulito(prod.get("body_html"), 600)
    titolo = testo_pulito(prod.get("title"), 200)

    migliore = min(varianti, key=lambda v: _prezzo(v.get("price")) or 10**9)
    prezzo = _prezzo(migliore.get("price"))
    pieno = _prezzo(migliore.get("compare_at_price"))

    fonte_marca = negozio.get("marca_da", "vendor")
    if fonte_marca == "titolo":
        marca = marca_da_titolo(titolo)
    elif fonte_marca == "descrizione":
        marca = marca_da_descrizione(dettagli)
    else:
        marca = str(prod.get("vendor") or "").strip()

    immagini = prod.get("images") or []
    return Capo(
        id=f"{negozio['id']}:{prod.get('id')}",
        fonte_id=negozio["id"],
        fonte=negozio["nome"],
        titolo=titolo,
        url=f"{base}/products/{prod.get('handle')}",
        immagine=foto_shopify(immagini[0].get("src") if immagini else ""),
        prezzo=prezzo,
        prezzo_pieno=pieno if pieno and prezzo and pieno > prezzo else None,
        marca=marca,
        taglia=taglia_shopify(prod, dettagli),
        genere=genere_shopify(prod, negozio.get("genere_predefinito", "")),
        tipo=str(prod.get("product_type") or "").strip(),
        etichette=etichette_utili(prod.get("tags")),
        dettagli=dettagli,
        # published_at è il momento in cui il pezzo è comparso in negozio
        # (REAWAKE ripubblica i pezzi del calendario dell'Avvento: contano da lì).
        pubblicato=prod.get("published_at") or prod.get("created_at"),
    )


def leggi_shopify(lettore: Lettore, negozio: dict[str, Any]) -> list[dict[str, Any]]:
    base = negozio["url"].rstrip("/")
    coll = negozio.get("collezione")
    url = f"{base}/collections/{coll}/products.json" if coll else f"{base}/products.json"
    prodotti: list[dict[str, Any]] = []
    pagina = 1
    while True:
        dati = lettore.json(url, params={"limit": SHOPIFY_PAGINA, "page": pagina})
        lotto = dati.get("products") if isinstance(dati, dict) else None
        if lotto is None:
            raise ErroreFonte("risposta senza 'products' (non è più un catalogo Shopify?)")
        prodotti.extend(lotto)
        if len(lotto) < SHOPIFY_PAGINA:
            return prodotti
        pagina += 1


# ---------------------------------------------------------------------------
# PrestaShop: le pagine di categoria rispondono in JSON se lo si chiede
# ---------------------------------------------------------------------------

_PEZZO_TAGLIA = re.compile(r"(?:fr|it|eu|de)?(?:3[2-9]|4\d|5[0-8])|xxs|xs|s|m|l|xl|xxl|xxxl")
_DOPO_GR = re.compile(r"\d{1,2}|xxs|xs|s|m|l|xl|xxl|xxxl|(?:fr|it|eu|de)\d{2}")
# Parole che LUXURYLOVE aggiunge in coda a quasi tutti gli indirizzi.
_CODA_SLUG = {"pre", "owned", "designer", "secondhand", "luxurylove", "neu", "neuwertig",
              "qualitaet", "und", "echtheit", "geprueft"}


def taglia_da_slug(slug: str) -> str:
    """LUXURYLOVE mette la taglia nell'indirizzo, prima della coda fissa:
    'daunenjacke-schwarz-silber-38-pre-owned-designer-secondhand-luxurylove' -> '38',
    'jetset-vintage-skianzug-damen-36-2509' -> '36' (2509 è una data),
    'moncler-daunenweste-grosse-3' -> '3', 'ralph-lauren-strickjacke-gr-l-...' -> 'L'."""
    pezzi = slug.lower().split("-")
    while pezzi and (pezzi[-1] in _CODA_SLUG or re.fullmatch(r"\d{4}", pezzi[-1])):
        pezzi.pop()
    # Dopo "gr" / "grosse" vale anche un numero piccolo: le taglie Moncler vanno da 0 a 6.
    for i, pezzo in enumerate(pezzi[:-1]):
        if pezzo in ("gr", "grosse", "groesse", "size") and _DOPO_GR.fullmatch(pezzi[i + 1]):
            return pezzi[i + 1].upper()
    return "/".join(p.upper() for p in pezzi[-2:] if _PEZZO_TAGLIA.fullmatch(p))


def da_prestashop(prod: dict[str, Any], negozio: dict[str, Any],
                  categoria: dict[str, Any]) -> Capo:
    url = prod.get("canonical_url") or prod.get("url") or ""
    slug = re.sub(r"^\d+-", "", urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    taglia = taglia_da_slug(slug)

    cover = prod.get("cover") or {}
    misure = cover.get("bySize") or {}
    immagine = ((misure.get("home_default") or {}).get("url")
                or (misure.get("large_default") or {}).get("url")
                or cover.get("url") or "")

    prezzo = _prezzo(prod.get("price_amount"))
    pieno = _prezzo(prod.get("regular_price_amount")) if prod.get("has_discount") else None
    marca = str(prod.get("manufacturer_name") or "").strip()
    return Capo(
        id=f"{negozio['id']}:{prod.get('id_product')}",
        fonte_id=negozio["id"],
        fonte=negozio["nome"],
        titolo=testo_pulito(prod.get("name"), 200),
        url=url,
        immagine=immagine,
        prezzo=prezzo,
        prezzo_pieno=pieno if pieno and prezzo and pieno > prezzo else None,
        marca=marca.title() if marca.isupper() else marca,
        taglia=taglia,
        genere=categoria.get("genere", ""),
        tipo=testo_pulito(prod.get("category_name")),
        # Lo slug dell'indirizzo descrive il pezzo meglio del nome ("jetset-vintage-skianzug-damen-36").
        etichette=[slug.replace("-", " ")] if slug else [],
        dettagli=testo_pulito(prod.get("description_short"), 600),
        pubblicato=None,
    )


def leggi_prestashop(lettore: Lettore, negozio: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    base = negozio["url"].rstrip("/")
    per_categoria: dict[str, list[dict[str, Any]]] = {}
    for cat in negozio.get("categorie") or []:
        path = cat["path"]
        prodotti: list[dict[str, Any]] = []
        pagina, pagine = 1, 1
        while pagina <= pagine:
            params = {"resultsPerPage": PRESTASHOP_PAGINA}
            if pagina > 1:
                params["page"] = pagina
            dati = lettore.json(base + path, params=params,
                                headers={"Accept": "application/json",
                                         "X-Requested-With": "XMLHttpRequest"})
            if not isinstance(dati, dict) or "products" not in dati:
                raise ErroreFonte(f"la categoria {path} non ha risposto con un elenco di prodotti")
            prodotti.extend(dati["products"])
            pagine = int((dati.get("pagination") or {}).get("pages_count") or 1)
            pagina += 1
        per_categoria[path] = prodotti
    return per_categoria


# ---------------------------------------------------------------------------
# Giro completo
# ---------------------------------------------------------------------------

def _leggi_fixture(cartella: Path, negozio: dict[str, Any]) -> Any:
    p = cartella / f"{negozio['id']}.json"
    if not p.exists():
        raise ErroreFonte(f"fixture mancante: {p.name}")
    return json.loads(p.read_text(encoding="utf-8"))


def leggi_negozio(negozio: dict[str, Any], cortesia: dict[str, Any],
                  fixtures: Path | None = None,
                  sess: requests.Session | None = None) -> tuple[list[Capo], SaluteFonte]:
    inizio = time.monotonic()
    salute = SaluteFonte(id=negozio["id"], nome=negozio["nome"], tipo=negozio["tipo"],
                         url=negozio["url"], ok=False, stato="", controllato_il=iso(now_utc()))
    lettore = Lettore(sess or build_session(), cortesia)
    capi: list[Capo] = []
    try:
        if negozio["tipo"] == "shopify":
            grezzi = (_leggi_fixture(fixtures, negozio)["products"] if fixtures
                      else leggi_shopify(lettore, negozio))
            salute.letti = len(grezzi)
            for prod in grezzi:
                capo = da_shopify(prod, negozio)
                if capo:
                    capi.append(capo)
        elif negozio["tipo"] == "prestashop":
            per_cat = (_leggi_fixture(fixtures, negozio)["categorie"] if fixtures
                       else leggi_prestashop(lettore, negozio))
            generi = {c["path"]: c for c in negozio.get("categorie") or []}
            visti: dict[str, Capo] = {}
            for path, prodotti in per_cat.items():
                for prod in prodotti:
                    salute.letti += 1
                    capo = da_prestashop(prod, negozio, generi.get(path, {}))
                    gia = visti.get(capo.id)
                    if gia is None:
                        visti[capo.id] = capo
                        capi.append(capo)
                    elif gia.genere and capo.genere and gia.genere != capo.genere:
                        # Lo stesso pezzo sta fra le cose da donna e da uomo.
                        gia.genere = "unisex"
        else:
            raise ErroreFonte(f"tipo di negozio sconosciuto: {negozio['tipo']}")
    except ErroreFonte as e:
        salute.stato = str(e)
        capi = []
    except Exception as e:  # un negozio rotto non deve fermare il giro
        log.exception("errore imprevisto su %s", negozio["id"])
        salute.stato = f"errore imprevisto: {e.__class__.__name__}"
        capi = []
    else:
        salute.ok = True
        salute.stato = "ok"
        salute.ultimo_ok = salute.controllato_il
    salute.disponibili = len(capi)
    salute.richieste = lettore.richieste
    salute.durata_s = round(time.monotonic() - inizio, 1)
    log.info("%s: %s - %d prodotti letti, %d disponibili, %d richieste in %.1fs",
             negozio["nome"], salute.stato, salute.letti, salute.disponibili,
             salute.richieste, salute.durata_s)
    return capi, salute


def fetch_all(negozi: list[dict[str, Any]], cortesia: dict[str, Any],
              fixtures: Path | None = None) -> tuple[list[Capo], list[SaluteFonte]]:
    """Legge i negozi in parallelo fra loro (host diversi), ognuno in sequenza al suo interno."""
    if not negozi:
        return [], []
    with ThreadPoolExecutor(max_workers=min(4, len(negozi))) as pool:
        esiti = list(pool.map(lambda n: leggi_negozio(n, cortesia, fixtures), negozi))
    capi = [c for lotto, _ in esiti for c in lotto]
    return capi, [s for _, s in esiti]
