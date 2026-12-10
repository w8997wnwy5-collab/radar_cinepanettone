import json

import pytest
from conftest import FIXTURES

from cinepanettone.fetch import (ErroreFonte, Lettore, da_prestashop, da_shopify, etichette_utili,
                                 foto_shopify, leggi_negozio, leggi_prestashop, leggi_shopify,
                                 marca_da_descrizione, marca_da_titolo, taglia_da_slug)

ZV = {"id": "zuerichvintage", "nome": "Zuerich Vintage", "tipo": "shopify",
      "url": "https://www.zuerichvintage.ch", "genere_predefinito": "donna", "marca_da": "descrizione"}
RA = {"id": "reawake", "nome": "REAWAKE", "tipo": "shopify", "url": "https://www.reawake.ch",
      "collezione": "available", "marca_da": "titolo"}
LL = {"id": "luxurylove", "nome": "LUXURYLOVE", "tipo": "prestashop", "url": "https://luxurylove.ch",
      "categorie": [{"path": "/damen/kleidung/", "genere": "donna"},
                    {"path": "/herren/kleidung/", "genere": "uomo"}]}
SENZA_PAUSA = {"pausa_secondi": 0, "timeout_secondi": 5, "max_richieste": 10}


def prodotti(nome):
    return json.loads((FIXTURES / f"{nome}.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Shopify
# ---------------------------------------------------------------------------

def test_da_shopify_campi_principali():
    p = prodotti("zuerichvintage")["products"][0]
    c = da_shopify(p, ZV)
    assert c.id == "zuerichvintage:1001"
    assert c.url == "https://www.zuerichvintage.ch/products/skianzug-rot-ellesse-s-m"
    assert c.marca == "Ellesse"            # dalla scheda: "Marke: Ellesse"
    assert c.taglia == "S/M"
    assert c.genere == "donna"
    assert c.prezzo == 149.0 and c.prezzo_pieno is None
    assert c.immagine.endswith("width=480")
    assert c.pubblicato == "2026-12-08T10:00:00+01:00"
    assert "80s" in c.etichette


def test_da_shopify_uomo_e_sconto():
    p = prodotti("zuerichvintage")["products"][1]
    c = da_shopify(p, ZV)
    assert c.genere == "uomo"              # "(Men)" nel titolo
    assert c.prezzo == 149.0 and c.prezzo_pieno == 199.0


def test_da_shopify_venduto_e_none():
    p = prodotti("zuerichvintage")["products"][2]
    assert da_shopify(p, ZV) is None


def test_da_shopify_taglia_dalle_varianti_disponibili_e_marca_dal_titolo():
    p = prodotti("reawake")["products"][0]
    c = da_shopify(p, RA)
    assert c.taglia == "FR38"              # FR40 è esaurita
    assert c.marca == "Moncler"
    assert c.genere == "donna"
    assert "Payout:CHF500" not in c.etichette and "X7210" not in c.etichette
    assert c.immagine.startswith("https://cdn.shopify.com/") and "width=480" in c.immagine
    assert "width=2000" not in c.immagine


def test_helper_marca_e_foto():
    assert marca_da_titolo("CHRISTIAN DIOR Lady D-Joy Bag") == "Christian Dior"
    assert marca_da_titolo("A vintage jacket") == ""
    assert marca_da_titolo("DOLCE & GABBANA Jacket") == "Dolce & Gabbana"
    assert marca_da_descrizione("Material: Wolle • Marke: Colmar • Grösse: M") == "Colmar"
    assert marca_da_descrizione("Marke: keine") == ""
    assert foto_shopify("") == ""
    assert foto_shopify("//cdn.shopify.com/a.jpg?v=1") == "https://cdn.shopify.com/a.jpg?v=1&width=480"
    assert etichette_utili("80s, Payout:CHF240, W2648, Skianzug") == ["80s", "Skianzug"]


# ---------------------------------------------------------------------------
# PrestaShop (LUXURYLOVE)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("slug,atteso", [
    ("daunenjacke-schwarz-silber-38-pre-owned-designer-secondhand-luxurylove", "38"),
    ("jetset-vintage-skianzug-damen-36-2509", "36"),
    ("moncler-daunenweste-grosse-3", "3"),
    ("ralph-lauren-strickjacke-gr-l-pre-owned-designer-secondhand-luxurylove", "L"),
    ("balmain-rote-biker-skinny-jeans-fr38", "FR38"),
    ("bottega-veneta-ledermantel-48-neu-2910", "48"),
    ("pullover-80-wolle-luis-trenker", ""),
    ("louis-vuitton-pilot-sonnenbrille-z1539-w-0812", ""),
    ("valentino-sonnenbrille-neu-braun-gold-pre-owned-secondhand-luxurylove", ""),
])
def test_taglia_da_slug(slug, atteso):
    assert taglia_da_slug(slug) == atteso


def test_da_prestashop():
    p = prodotti("luxurylove")["categorie"]["/damen/kleidung/"][0]
    c = da_prestashop(p, LL, {"genere": "donna"})
    assert c.id == "luxurylove:14463"
    assert c.marca == "Jet Set"            # "JET SET" in maiuscolo -> title case
    assert c.taglia == "36"
    assert c.prezzo == 200.0 and c.prezzo_pieno == 250.0
    assert c.immagine == "https://luxurylove.ch/1-home_default/jetset.jpg"
    assert c.etichette == ["jetset vintage skianzug damen 36 2509"]


def test_stesso_pezzo_in_due_categorie_diventa_unisex():
    capi, salute = leggi_negozio(LL, SENZA_PAUSA, fixtures=FIXTURES)
    assert salute.ok and salute.letti == 3 and salute.disponibili == 2
    weste = [c for c in capi if c.id == "luxurylove:10101"]
    assert len(weste) == 1 and weste[0].genere == "unisex"


# ---------------------------------------------------------------------------
# Rete finta: paginazione, blocchi, errori
# ---------------------------------------------------------------------------

class Risposta:
    def __init__(self, dati=None, status=200, headers=None):
        self.dati = dati
        self.status_code = status
        self.headers = {"content-type": "application/json; charset=utf-8"}
        self.headers.update(headers or {})

    def json(self):
        if isinstance(self.dati, Exception):
            raise self.dati
        return self.dati


class SessioneFinta:
    def __init__(self, risposte):
        self.risposte = list(risposte)
        self.chiamate = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.chiamate.append((url, dict(params or {})))
        return self.risposte.pop(0)


def test_shopify_pagina_finche_serve(monkeypatch):
    import cinepanettone.fetch as f
    monkeypatch.setattr(f, "SHOPIFY_PAGINA", 2)
    sess = SessioneFinta([Risposta({"products": [{"id": 1}, {"id": 2}]}),
                          Risposta({"products": [{"id": 3}]})])
    out = leggi_shopify(Lettore(sess, SENZA_PAUSA), RA)
    assert [p["id"] for p in out] == [1, 2, 3]
    assert sess.chiamate[0][0] == "https://www.reawake.ch/collections/available/products.json"
    assert [c[1]["page"] for c in sess.chiamate] == [1, 2]


def test_prestashop_segue_le_pagine():
    sess = SessioneFinta([
        Risposta({"products": [{"id_product": 1}], "pagination": {"pages_count": 2}}),
        Risposta({"products": [{"id_product": 2}], "pagination": {"pages_count": 2}}),
        Risposta({"products": [{"id_product": 3}], "pagination": {"pages_count": 1}}),
    ])
    out = leggi_prestashop(Lettore(sess, SENZA_PAUSA), LL)
    assert [p["id_product"] for p in out["/damen/kleidung/"]] == [1, 2]
    assert [p["id_product"] for p in out["/herren/kleidung/"]] == [3]
    assert "page" not in sess.chiamate[0][1] and sess.chiamate[1][1]["page"] == 2


def test_blocco_cloudflare_riconosciuto():
    sess = SessioneFinta([Risposta(None, 403, {"cf-mitigated": "challenge", "content-type": "text/html"})])
    with pytest.raises(ErroreFonte, match="Cloudflare"):
        Lettore(sess, SENZA_PAUSA).json("https://example.invalid/products.json")


def test_risposta_non_json_e_un_errore():
    sess = SessioneFinta([Risposta(None, 200, {"content-type": "text/html"})])
    with pytest.raises(ErroreFonte, match="JSON"):
        Lettore(sess, SENZA_PAUSA).json("https://example.invalid/products.json")


def test_tetto_di_richieste():
    sess = SessioneFinta([Risposta({"products": []})] * 3)
    lettore = Lettore(sess, {**SENZA_PAUSA, "max_richieste": 2})
    lettore.json("https://example.invalid/a")
    lettore.json("https://example.invalid/b")
    with pytest.raises(ErroreFonte, match="tetto"):
        lettore.json("https://example.invalid/c")


def test_negozio_in_errore_non_restituisce_capi_parziali():
    sess = SessioneFinta([Risposta(None, 503)])
    capi, salute = leggi_negozio(RA, SENZA_PAUSA, sess=sess)
    assert capi == []
    assert not salute.ok and salute.stato == "HTTP 503"
    assert salute.ultimo_ok is None
