"""Caricamento e controllo di config/fonti.yaml e config/look.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

TIPI_NEGOZIO = ("shopify", "prestashop")
GENERI = ("donna", "uomo", "unisex")
MARCA_DA = ("titolo", "descrizione", "vendor")
_ID = re.compile(r"^[a-z0-9_]+$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class Config:
    root: Path
    fonti: dict[str, Any] = field(default_factory=dict)
    look_cfg: dict[str, Any] = field(default_factory=dict)

    # ---- fonti ---------------------------------------------------------------
    @property
    def negozi(self) -> list[dict[str, Any]]:
        return list(self.fonti.get("negozi") or [])

    @property
    def marketplace(self) -> list[dict[str, Any]]:
        return list(self.fonti.get("marketplace") or [])

    @property
    def cortesia(self) -> dict[str, Any]:
        base = {"pausa_secondi": 1.0, "timeout_secondi": 30, "max_richieste": 40}
        base.update(self.fonti.get("cortesia") or {})
        return base

    # ---- look ----------------------------------------------------------------
    @property
    def look(self) -> list[dict[str, Any]]:
        return list(self.look_cfg.get("look") or [])

    @property
    def soglie(self) -> dict[str, int]:
        base = {"min_look": 12, "min_score": 30, "doc": 70, "ci_sta": 50}
        base.update(self.look_cfg.get("soglie") or {})
        return {k: int(v) for k, v in base.items()}

    @property
    def tetti(self) -> dict[str, int]:
        base = {"look": 50, "epoca": 20, "marche": 15, "colori": 12}
        base.update(self.look_cfg.get("tetti") or {})
        return {k: int(v) for k, v in base.items()}

    # ---- controllo -----------------------------------------------------------
    def validate(self) -> list[str]:
        errori: list[str] = []
        errori += self._valida_negozi()
        errori += self._valida_marketplace()
        errori += self._valida_look()
        return errori

    def _valida_negozi(self) -> list[str]:
        errori: list[str] = []
        visti: set[str] = set()
        if not self.negozi:
            errori.append("fonti.yaml: nessun negozio in `negozi`")
        for n, neg in enumerate(self.negozi):
            dove = f"fonti.yaml negozi[{n}]"
            nid = str(neg.get("id", ""))
            if not _ID.match(nid):
                errori.append(f"{dove}: id mancante o non valido (solo minuscole, cifre e _)")
            elif nid in visti:
                errori.append(f"{dove}: id '{nid}' ripetuto")
            visti.add(nid)
            if not neg.get("nome"):
                errori.append(f"{dove} ({nid}): manca `nome`")
            if neg.get("tipo") not in TIPI_NEGOZIO:
                errori.append(f"{dove} ({nid}): `tipo` deve essere uno di {', '.join(TIPI_NEGOZIO)}")
            url = str(neg.get("url", ""))
            if not url.startswith("https://") or url.rstrip("/").count("/") != 2:
                errori.append(f"{dove} ({nid}): `url` deve essere la home https del negozio, senza percorso")
            if neg.get("genere_predefinito") and neg["genere_predefinito"] not in GENERI:
                errori.append(f"{dove} ({nid}): `genere_predefinito` deve essere uno di {', '.join(GENERI)}")
            if neg.get("marca_da") and neg["marca_da"] not in MARCA_DA:
                errori.append(f"{dove} ({nid}): `marca_da` deve essere uno di {', '.join(MARCA_DA)}")
            if neg.get("tipo") == "prestashop":
                cats = neg.get("categorie") or []
                if not cats:
                    errori.append(f"{dove} ({nid}): un negozio prestashop ha bisogno di `categorie`")
                for c in cats:
                    path = str((c or {}).get("path", ""))
                    if not (path.startswith("/") and path.endswith("/")):
                        errori.append(f"{dove} ({nid}): categoria '{path}' deve iniziare e finire con /")
                    if (c or {}).get("genere") and c["genere"] not in GENERI:
                        errori.append(f"{dove} ({nid}): genere '{c['genere']}' non valido in {path}")
        return errori

    def _valida_marketplace(self) -> list[str]:
        errori: list[str] = []
        id_look = {lk.get("id") for lk in self.look}
        visti: set[str] = set()
        for n, m in enumerate(self.marketplace):
            dove = f"fonti.yaml marketplace[{n}]"
            mid = str(m.get("id", ""))
            if not _ID.match(mid):
                errori.append(f"{dove}: id mancante o non valido")
            elif mid in visti:
                errori.append(f"{dove}: id '{mid}' ripetuto")
            visti.add(mid)
            if not m.get("nome"):
                errori.append(f"{dove} ({mid}): manca `nome`")
            cerca, apri = m.get("cerca"), m.get("apri")
            if bool(cerca) == bool(apri):
                errori.append(f"{dove} ({mid}): serve `cerca` oppure `apri` (uno solo)")
            if cerca and ("{q}" not in cerca or not cerca.startswith("https://")):
                errori.append(f"{dove} ({mid}): `cerca` deve essere https e contenere {{q}}")
            if apri and not str(apri).startswith("https://"):
                errori.append(f"{dove} ({mid}): `apri` deve essere https")
            for lid in m.get("look") or []:
                if lid not in id_look:
                    errori.append(f"{dove} ({mid}): look '{lid}' sconosciuto")
        return errori

    def _valida_look(self) -> list[str]:
        errori: list[str] = []
        if not self.look:
            errori.append("look.yaml: nessun look")
        visti: set[str] = set()
        for n, lk in enumerate(self.look):
            dove = f"look.yaml look[{n}]"
            lid = str(lk.get("id", ""))
            if not _ID.match(lid):
                errori.append(f"{dove}: id mancante o non valido")
            elif lid in visti:
                errori.append(f"{dove}: id '{lid}' ripetuto")
            visti.add(lid)
            if not lk.get("nome"):
                errori.append(f"{dove} ({lid}): manca `nome`")
            if not _HEX.match(str(lk.get("colore", ""))):
                errori.append(f"{dove} ({lid}): `colore` deve essere un esadecimale tipo \"#ff3ea5\"")
            if not lk.get("solo_ricerche") and not lk.get("termini"):
                errori.append(f"{dove} ({lid}): servono `termini` (oppure solo_ricerche: true)")
            errori += _valida_termini(lk.get("termini") or [], f"{dove} ({lid})", positivi=True)
        for blocco, positivi in (("epoca", True), ("marche", True), ("colori", True), ("penalita", False)):
            errori += _valida_termini(self.look_cfg.get(blocco) or [], f"look.yaml {blocco}", positivi)
        for v in self.look_cfg.get("epoca") or []:
            if isinstance(v, dict) and v.get("dove") not in (None, "titolo"):
                errori.append(f"look.yaml epoca '{v.get('t')}': `dove` può valere solo titolo")
        for n, t in enumerate(self.look_cfg.get("escludi") or []):
            if not isinstance(t, str) or not t.strip(" *"):
                errori.append(f"look.yaml escludi[{n}]: termine vuoto")
        s = self.soglie
        if not (0 < s["min_score"] <= s["ci_sta"] <= s["doc"] <= 100):
            errori.append("look.yaml soglie: serve 0 < min_score <= ci_sta <= doc <= 100")
        return errori


def _valida_termini(voci: list[Any], dove: str, positivi: bool) -> list[str]:
    errori: list[str] = []
    for n, v in enumerate(voci):
        if not isinstance(v, dict) or "t" not in v or "p" not in v:
            errori.append(f"{dove} termine {n}: serve la forma {{t: parola, p: punti}}")
            continue
        if not str(v["t"]).strip(" *"):
            errori.append(f"{dove} termine {n}: parola vuota")
        try:
            p = int(v["p"])
        except (TypeError, ValueError):
            errori.append(f"{dove} '{v['t']}': i punti devono essere un numero intero")
            continue
        if positivi and p <= 0:
            errori.append(f"{dove} '{v['t']}': i punti devono essere positivi")
        if not positivi and p >= 0:
            errori.append(f"{dove} '{v['t']}': una penalità deve essere negativa")
    return errori


def _leggi_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"manca {path}")
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(root: str | Path | None = None) -> Config:
    base = Path(root or ".").resolve()
    return Config(
        root=base,
        fonti=_leggi_yaml(base / "config" / "fonti.yaml"),
        look_cfg=_leggi_yaml(base / "config" / "look.yaml"),
    )
