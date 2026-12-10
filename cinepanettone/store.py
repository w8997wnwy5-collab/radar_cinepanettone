"""Archivio in data/capi.json.

È la vetrina corrente più un po' di memoria: quando il radar ha visto un pezzo
per la prima volta, com'è andato l'ultimo giro su ogni negozio, quanti pezzi
nuovi sono arrivati giorno per giorno. È versionato in git: il diff di ogni
giorno mostra esattamente cosa è entrato e cosa è stato venduto.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .models import Capo, SaluteFonte, iso, now_utc

SCHEMA = 1
MAX_CAPI = 800          # tetto di sicurezza: la vetrina reale sta sotto i 200 pezzi
GIORNI_REGISTRO = 60


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.dati: dict[str, Any] = {"schema": SCHEMA, "primo_giro_il": None,
                                     "aggiornato_il": None, "capi": [], "fonti": {},
                                     "giorni": []}

    # ---- I/O ------------------------------------------------------------------
    def load(self) -> "Store":
        if self.path.exists():
            try:
                self.dati = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                # Un archivio rovinato non deve fermare il giro: si riparte da zero.
                pass
        for chiave, vuoto in (("capi", []), ("fonti", {}), ("giorni", [])):
            self.dati.setdefault(chiave, vuoto)
        self.dati.setdefault("primo_giro_il", None)
        return self

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.dati["schema"] = SCHEMA
        self.path.write_text(json.dumps(self.dati, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")

    # ---- vetrina ----------------------------------------------------------------
    @property
    def capi(self) -> list[Capo]:
        return [Capo.from_dict(raw) for raw in self.dati.get("capi", [])]

    def merge(self, nuovi: list[Capo], negozi_letti: set[str],
              negozi_configurati: set[str]) -> dict[str, int]:
        """Unisce il giro di oggi alla vetrina.

        Per un negozio letto con successo la vetrina viene sostituita: quello che
        non c'è più è stato venduto (o non è più in stile). Per un negozio che oggi
        non ha risposto restano i pezzi dell'ultimo giro riuscito: un errore di
        rete non deve svuotare la vetrina. I negozi tolti dalla configurazione
        escono del tutto.
        """
        adesso = iso(now_utc())
        primo_giro = not self.dati.get("primo_giro_il")
        precedenti = {raw["id"]: raw for raw in self.dati.get("capi", [])}

        vetrina: dict[str, dict[str, Any]] = {}
        n_nuovi = 0
        for capo in nuovi:
            prima = precedenti.get(capo.id)
            if prima:
                capo.visto_il = prima.get("visto_il") or adesso
            else:
                capo.visto_il = adesso
                n_nuovi += 1
            capo.aggiornato_il = adesso
            vetrina[capo.id] = capo.to_dict()

        tolti = 0
        for cid, raw in precedenti.items():
            if cid in vetrina:
                continue
            fonte = raw.get("fonte_id")
            if fonte in negozi_letti or fonte not in negozi_configurati:
                tolti += 1
                continue
            vetrina[cid] = raw

        ordinati = sorted(vetrina.values(), key=lambda r: (-int(r.get("score", 0)), r.get("titolo", "")))
        self.dati["capi"] = ordinati[:MAX_CAPI]
        if primo_giro:
            self.dati["primo_giro_il"] = adesso
        self.dati["aggiornato_il"] = adesso
        self._registra_giorno(adesso[:10], 0 if primo_giro else n_nuovi, tolti)
        return {"nuovi": n_nuovi, "tolti": tolti, "totale": len(self.dati["capi"]),
                "primo_giro": int(primo_giro)}

    def _registra_giorno(self, giorno: str, nuovi: int, tolti: int) -> None:
        registro: list[dict[str, Any]] = self.dati.setdefault("giorni", [])
        if registro and registro[-1].get("giorno") == giorno:
            voce = registro[-1]
        else:
            voce = {"giorno": giorno, "nuovi": 0, "venduti": 0, "in_vetrina": 0}
            registro.append(voce)
        voce["nuovi"] += nuovi
        voce["venduti"] += tolti
        voce["in_vetrina"] = len(self.dati["capi"])
        del registro[:-GIORNI_REGISTRO]

    def reclassify(self, cfg: Any) -> int:
        """Riallinea la vetrina a config/look.yaml senza toccare la rete.

        Può solo togliere o riordinare: un pezzo che con le regole vecchie era
        rimasto fuori rientra al prossimo giro, che rilegge i cataloghi interi.
        Ritorna quanti pezzi sono usciti.
        """
        from .classify import classify_all

        prima = self.capi
        dopo = classify_all(prima, cfg)
        self.dati["capi"] = [c.to_dict() for c in dopo]
        return len(prima) - len(dopo)

    # ---- stato dei negozi -------------------------------------------------------
    def update_health(self, salute: list[SaluteFonte]) -> None:
        """Conserva l'ultimo successo noto anche quando il giro corrente fallisce."""
        registro = self.dati.setdefault("fonti", {})
        for s in salute:
            precedente = registro.get(s.id, {})
            if not s.ultimo_ok:
                s.ultimo_ok = precedente.get("ultimo_ok")
            registro[s.id] = asdict(s)

    def prune_health(self, id_configurati: set[str]) -> list[str]:
        registro = self.dati.setdefault("fonti", {})
        via = [k for k in registro if k not in id_configurati]
        for k in via:
            del registro[k]
        return via
