"""Quanto è "cinepanettone" un capo.

Il punteggio (0-100) è la somma di quattro contributi dichiarati in
config/look.yaml, ognuno con il suo tetto:

    look     il look più vicino (pellicce, tuta da sci, Moon Boot, ...)
  + epoca    anni '80, vintage, retro (cercati anche nella descrizione)
  + marche   Moncler, Colmar, Ellesse, Vuarnet, Fiorucci, ...
  + colori   fluo, fucsia, turchese, metallizzato, leopardo
  + penalità costumi da bagno, sandali, estate

Un capo che non raggiunge nessun look resta fuori, qualunque sia il resto: il
radar cerca uno stile preciso, non tutto il vintage.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any, Iterable

from .config import Config
from .models import Capo

LIVELLI = {"doc": "Cortina doc", "ci_sta": "Ci sta", "forse": "Da valutare"}


def normalizza(testo: str) -> str:
    """Minuscole, senza accenti né punteggiatura: 'Après-Ski' -> 'apres ski', "80's" -> '80s'."""
    t = unicodedata.normalize("NFKD", str(testo or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("ß", "ss").replace("ø", "o").replace("æ", "ae").replace("œ", "oe")
    t = re.sub(r"['’`´]", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


@lru_cache(maxsize=4096)
def pattern(termine: str) -> re.Pattern[str]:
    """'*' vale qualsiasi lettera, anche nessuna; senza '*' la parola deve essere intera.

    `ski` non si aggancia dentro `skinny`, `*pelz*` sì dentro `kunstpelzmantel`.
    """
    pezzi = [re.escape(normalizza(p)) for p in str(termine).split("*")]
    corpo = "[a-z0-9]*".join(pezzi)
    return re.compile(rf"(?<![a-z0-9]){corpo}(?![a-z0-9])")


def cerca(voci: Iterable[dict[str, Any]] | None, testo: str) -> tuple[int, list[str]]:
    """Somma i punti dei termini presenti (ognuno una volta) e ritorna le parole trovate."""
    totale = 0
    trovate: list[str] = []
    for voce in voci or []:
        m = pattern(str(voce["t"])).search(testo)
        if m:
            totale += int(voce["p"])
            if m.group(0) not in trovate:
                trovate.append(m.group(0))
    return totale, trovate


def escluso(termini: Iterable[str] | None, testo: str) -> str | None:
    for t in termini or []:
        m = pattern(str(t)).search(testo)
        if m:
            return m.group(0)
    return None


def testo_forte(capo: Capo) -> str:
    """Quello che il negozio dice del pezzo in modo diretto: titolo, marca, tipo, etichette."""
    return normalizza(" | ".join([capo.titolo, capo.marca, capo.tipo, " ".join(capo.etichette)]))


def classify(capo: Capo, cfg: Config) -> Capo | None:
    """Assegna look, punteggio e livello. None se il capo non è in stile."""
    lc = cfg.look_cfg
    tetti, soglie = cfg.tetti, cfg.soglie
    forte = testo_forte(capo)

    if escluso(lc.get("escludi"), forte):
        return None

    candidati: list[tuple[int, str, list[str]]] = []
    for look in cfg.look:
        if look.get("solo_ricerche"):
            continue
        punti, parole = cerca(look.get("termini"), forte)
        punti = min(punti, tetti["look"])
        if punti >= soglie["min_look"]:
            candidati.append((punti, look["id"], parole))
    if not candidati:
        return None
    candidati.sort(key=lambda c: -c[0])

    p_look, _, parole_look = candidati[0]
    con_descrizione = f"{forte} | {normalizza(capo.dettagli)}"
    p_epoca, parole_epoca = 0, []
    for voce in lc.get("epoca") or []:
        dove = forte if voce.get("dove") == "titolo" else con_descrizione
        p, parole = cerca([voce], dove)
        p_epoca += p
        parole_epoca += [w for w in parole if w not in parole_epoca]
    p_marche, parole_marche = cerca(lc.get("marche"), forte)
    p_colori, parole_colori = cerca(lc.get("colori"), forte)
    p_pen, parole_pen = cerca(lc.get("penalita"), forte)

    punti = {
        "look": p_look,
        "epoca": min(p_epoca, tetti["epoca"]),
        "marche": min(p_marche, tetti["marche"]),
        "colori": min(p_colori, tetti["colori"]),
        "penalita": p_pen,
    }
    score = max(0, min(100, sum(punti.values())))

    if score >= soglie["doc"]:
        livello = "doc"
    elif score >= soglie["ci_sta"]:
        livello = "ci_sta"
    else:
        livello = "forse"

    spiegazione: list[str] = []
    for parola in parole_look + parole_marche + parole_epoca + parole_colori:
        if parola not in spiegazione:
            spiegazione.append(parola)
    spiegazione += [f"−{p}" for p in parole_pen]

    capo.look = [cid for _, cid, _ in candidati]
    capo.score = score
    capo.livello = livello
    capo.match = spiegazione[:8]
    capo.punti = punti
    return capo


def classify_all(capi: list[Capo], cfg: Config) -> list[Capo]:
    """Tiene solo i capi in stile, dal più cinepanettone al meno."""
    minimo = cfg.soglie["min_score"]
    tenuti = [c for c in (classify(c, cfg) for c in capi) if c and c.score >= minimo]
    tenuti.sort(key=lambda c: (-c.score, c.titolo))
    return tenuti
