"""Uscite per GitHub Pages: docs/data/capi.json (i dati) e docs/index.html (la pagina)."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any

from .classify import LIVELLI
from .config import Config
from .models import Capo, iso, now_utc, parse_iso

TEMPLATE = Path(__file__).parent / "templates" / "dashboard.html"
GIORNI_NOVITA = 3
# Campi che servono solo alla classificazione: nella pagina sarebbero peso morto.
_SOLO_ARCHIVIO = ("dettagli", "etichette")


def quando_e_arrivato(capo: Capo, primo_giro_il: str | None):
    """La data del negozio se c'è; altrimenti la prima volta che l'abbiamo visto,
    ma non se era il primo giro in assoluto (lì tutto sembrerebbe nuovo)."""
    d = parse_iso(capo.pubblicato)
    if d:
        return d
    visto, primo = parse_iso(capo.visto_il), parse_iso(primo_giro_il)
    if visto and primo and visto > primo + timedelta(minutes=30):
        return visto
    return None


def build_payload(cfg: Config, capi: list[Capo], fonti: dict[str, Any],
                  dati_store: dict[str, Any]) -> dict[str, Any]:
    adesso = now_utc()
    soglia_novita = adesso - timedelta(days=GIORNI_NOVITA)
    primo = dati_store.get("primo_giro_il")
    nuovi = [c for c in capi if (quando_e_arrivato(c, primo) or soglia_novita) > soglia_novita]

    ordine_negozi = [n["id"] for n in cfg.negozi]
    salute = [fonti[i] for i in ordine_negozi if i in fonti]

    stats = {
        "totale": len(capi),
        "nuovi": len(nuovi),
        "per_livello": dict(Counter(c.livello for c in capi)),
        "per_look": dict(Counter(c.look[0] for c in capi if c.look)),
        "per_negozio": dict(Counter(c.fonte_id for c in capi)),
        "negozi_ok": sum(1 for f in salute if f.get("ok")),
        "negozi_totali": len(cfg.negozi),
    }

    def pubblico(c: Capo) -> dict[str, Any]:
        d = c.to_dict()
        for k in _SOLO_ARCHIVIO:
            d.pop(k, None)
        arrivo = quando_e_arrivato(c, primo)
        d["arrivato_il"] = iso(arrivo) if arrivo else None
        return d

    return {
        "generato_il": iso(adesso),
        "aggiornato_il": dati_store.get("aggiornato_il"),
        "primo_giro_il": primo,
        "giorni_novita": GIORNI_NOVITA,
        "soglie": cfg.soglie,
        "tetti": cfg.tetti,
        "livelli": LIVELLI,
        "look": [{k: lk.get(k) for k in ("id", "nome", "colore", "descrizione", "ricerche", "solo_ricerche")}
                 for lk in cfg.look],
        "negozi": [{k: n.get(k) for k in ("id", "nome", "dove", "url", "tipo")} for n in cfg.negozi],
        "marketplace": [{k: m.get(k) for k in ("id", "nome", "cerca", "apri", "look")}
                        for m in cfg.marketplace],
        "capi": [pubblico(c) for c in capi],
        "fonti": salute,
        "giorni": dati_store.get("giorni", []),
        "stats": stats,
    }


def write_outputs(cfg: Config, payload: dict[str, Any]) -> list[Path]:
    docs = cfg.root / "docs"
    (docs / "data").mkdir(parents=True, exist_ok=True)
    dati = docs / "data" / "capi.json"
    dati.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8")
    index = docs / "index.html"
    shutil.copyfile(TEMPLATE, index)
    (docs / ".nojekyll").write_text("", encoding="utf-8")
    return [dati, index]
