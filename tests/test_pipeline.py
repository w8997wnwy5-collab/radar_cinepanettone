"""Il giro completo da riga di comando, sui cataloghi finti di tests/fixtures."""

import json
import re

from conftest import FIXTURES

from cinepanettone.cli import main
from cinepanettone.render import TEMPLATE


def leggi(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_update_scrive_archivio_e_pagina(progetto):
    assert main(["update", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0

    archivio = leggi(progetto / "data" / "capi.json")
    pagina = leggi(progetto / "docs" / "data" / "capi.json")
    assert (progetto / "docs" / "index.html").read_text(encoding="utf-8") == TEMPLATE.read_text(encoding="utf-8")
    assert (progetto / "docs" / ".nojekyll").exists()

    ids = [c["id"] for c in archivio["capi"]]
    assert "zuerichvintage:1001" in ids            # Ellesse anni '80
    assert "zuerichvintage:1003" not in ids        # venduto
    assert "zuerichvintage:1004" not in ids        # non in stile
    assert "zuerichvintage:1005" not in ids        # escluso (arredamento)
    assert ids.count("luxurylove:10101") == 1      # due categorie, un pezzo solo

    # la pagina non si porta dietro i campi che servono solo alla classificazione
    assert all("dettagli" not in c and "etichette" not in c for c in pagina["capi"])
    assert {"generato_il", "soglie", "tetti", "livelli", "look", "negozi", "marketplace",
            "capi", "fonti", "giorni", "stats"} <= set(pagina)
    assert pagina["stats"]["negozi_ok"] == pagina["stats"]["negozi_totali"] == 3
    assert [f["id"] for f in pagina["fonti"]] == ["zuerichvintage", "reawake", "luxurylove"]
    assert all(f["tenuti"] <= f["disponibili"] <= f["letti"] for f in pagina["fonti"])
    assert pagina["capi"] == sorted(pagina["capi"], key=lambda c: -c["score"])


def test_secondo_giro_riconosce_venduti_e_conserva_le_date(progetto, tmp_path):
    assert main(["update", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0
    primo = {c["id"]: c for c in leggi(progetto / "data" / "capi.json")["capi"]}

    # Il giorno dopo l'Ellesse è stato venduto: sparisce dal catalogo di Zuerich Vintage.
    domani = tmp_path / "domani"
    domani.mkdir()
    for nome in ("reawake", "luxurylove"):
        (domani / f"{nome}.json").write_text((FIXTURES / f"{nome}.json").read_text(encoding="utf-8"),
                                             encoding="utf-8")
    zv = leggi(FIXTURES / "zuerichvintage.json")
    zv["products"] = [p for p in zv["products"] if p["id"] != 1001]
    (domani / "zuerichvintage.json").write_text(json.dumps(zv), encoding="utf-8")

    assert main(["update", "--root", str(progetto), "--fixtures", str(domani)]) == 0
    secondo = {c["id"]: c for c in leggi(progetto / "data" / "capi.json")["capi"]}
    assert "zuerichvintage:1001" not in secondo
    for cid, c in secondo.items():
        assert c["visto_il"] == primo[cid]["visto_il"]


def test_negozio_che_non_risponde_non_svuota_la_vetrina(progetto, tmp_path):
    assert main(["update", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0
    prima = {c["id"] for c in leggi(progetto / "data" / "capi.json")["capi"] if c["fonte_id"] == "reawake"}

    parziale = tmp_path / "parziale"            # manca reawake.json: il negozio "non risponde"
    parziale.mkdir()
    for nome in ("zuerichvintage", "luxurylove"):
        (parziale / f"{nome}.json").write_text((FIXTURES / f"{nome}.json").read_text(encoding="utf-8"),
                                               encoding="utf-8")
    assert main(["update", "--root", str(progetto), "--fixtures", str(parziale)]) == 0

    dopo = leggi(progetto / "docs" / "data" / "capi.json")
    assert {c["id"] for c in dopo["capi"] if c["fonte_id"] == "reawake"} == prima
    reawake = [f for f in dopo["fonti"] if f["id"] == "reawake"][0]
    assert reawake["ok"] is False and reawake["ultimo_ok"]
    assert dopo["stats"]["negozi_ok"] == 2


def test_nessun_negozio_raggiungibile_e_un_errore(progetto, tmp_path):
    vuota = tmp_path / "vuota"
    vuota.mkdir()
    assert main(["update", "--root", str(progetto), "--fixtures", str(vuota)]) == 1


def test_dry_run_non_scrive(progetto):
    assert main(["update", "--dry-run", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0
    assert not (progetto / "data" / "capi.json").exists()
    assert not (progetto / "docs").exists()


def test_render_e_stats_senza_rete(progetto, capsys):
    assert main(["update", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0
    assert main(["render", "--root", str(progetto)]) == 0
    capsys.readouterr()
    assert main(["stats", "--root", str(progetto)]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["totale"] > 0 and stats["negozi_totali"] == 3


def test_validate(progetto):
    assert main(["validate", "--root", str(progetto)]) == 0
    assert main(["--root", str(progetto), "validate"]) == 0


# ---------------------------------------------------------------------------
# La pagina
# ---------------------------------------------------------------------------

def test_la_pagina_non_carica_niente_da_fuori():
    """Niente CDN, font o script esterni: la pagina vive solo dei suoi dati."""
    # L'unico "http://" ammesso è lo spazio dei nomi SVG della favicon: non è una richiesta.
    html = TEMPLATE.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
    assert not re.search(r"https?://", html)
    assert not re.search(r"<script[^>]+src=", html)
    assert not re.search(r"<link[^>]+stylesheet", html)


def test_la_pagina_legge_i_campi_che_il_render_scrive(progetto):
    assert main(["update", "--root", str(progetto), "--fixtures", str(FIXTURES)]) == 0
    html = TEMPLATE.read_text(encoding="utf-8")
    pagina = leggi(progetto / "docs" / "data" / "capi.json")
    for chiave in ("aggiornato_il", "giorni_novita", "soglie", "tetti", "livelli", "look",
                   "negozi", "marketplace", "capi", "fonti", "giorni", "stats"):
        assert chiave in pagina and f"D.{chiave}" in html, chiave
    capo = pagina["capi"][0]
    for campo in ("titolo", "url", "immagine", "prezzo", "prezzo_pieno", "marca", "taglia", "genere",
                  "fonte", "fonte_id", "look", "score", "livello", "match", "punti", "arrivato_il"):
        assert campo in capo and f"c.{campo}" in html, campo
    assert 'fetch("data/capi.json"' in html

