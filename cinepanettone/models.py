"""Modello dei dati: un capo trovato in un negozio e lo stato di una fonte."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import Any


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    return d.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


@dataclass
class Capo:
    """Un pezzo in vendita, così come lo descrive il negozio."""

    id: str                      # "<fonte>:<id del negozio>", stabile fra un giro e l'altro
    fonte_id: str
    fonte: str
    titolo: str
    url: str
    immagine: str = ""
    prezzo: float | None = None
    prezzo_pieno: float | None = None   # prezzo prima dello sconto, se c'è uno sconto
    marca: str = ""
    taglia: str = ""
    genere: str = ""                    # donna | uomo | unisex | "" (non detto)
    tipo: str = ""                      # tipo di prodotto o categoria del negozio
    etichette: list[str] = field(default_factory=list)
    dettagli: str = ""                  # descrizione breve: serve solo a riconoscere l'epoca
    pubblicato: str | None = None       # data di inserimento nel negozio, se la dà
    visto_il: str | None = None         # primo giro in cui il radar l'ha visto
    aggiornato_il: str | None = None    # ultimo giro in cui era ancora in vendita
    # --- classificazione (rifatta a ogni giro) ---------------------------
    look: list[str] = field(default_factory=list)
    score: int = 0
    livello: str = ""
    match: list[str] = field(default_factory=list)
    punti: dict[str, int] = field(default_factory=dict)   # look, epoca, marche, colori, penalita

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Capo":
        noti = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in noti})


@dataclass
class SaluteFonte:
    """Com'è andata la lettura di un negozio nell'ultimo giro."""

    id: str
    nome: str
    tipo: str
    url: str
    ok: bool
    stato: str                          # "ok", "HTTP 403", "errore di rete: ...", ...
    letti: int = 0                      # prodotti restituiti dal negozio
    disponibili: int = 0                # di cui ancora acquistabili
    tenuti: int = 0                     # di cui in stile cinepanettone
    richieste: int = 0
    durata_s: float = 0.0
    controllato_il: str | None = None
    ultimo_ok: str | None = None
