import copy
from urllib.parse import quote

from cinepanettone.config import Config


def test_la_configurazione_del_repository_e_valida(cfg):
    assert cfg.validate() == []


def test_ogni_look_ha_ricerche_pronte(cfg):
    for lk in cfg.look:
        assert lk.get("ricerche"), f"il look {lk['id']} non ha ricerche pronte"


def test_ricerche_pronte_dei_marketplace(cfg):
    """Gli indirizzi 'cerca' si compongono con la ricerca codificata, come fa la pagina."""
    for m in cfg.marketplace:
        if m.get("cerca"):
            url = m["cerca"].replace("{q}", quote("Moon Boot 80er"))
            assert url.startswith("https://") and "Moon%20Boot%2080er" in url
        else:
            assert m["apri"].startswith("https://")


def _rotta(cfg, modifica):
    fonti, look = copy.deepcopy(cfg.fonti), copy.deepcopy(cfg.look_cfg)
    modifica(fonti, look)
    return Config(root=cfg.root, fonti=fonti, look_cfg=look).validate()


def test_errori_dei_negozi(cfg):
    def m(fonti, look):
        fonti["negozi"][0]["id"] = "Zuerich Vintage"
        fonti["negozi"][1]["url"] = "https://www.reawake.ch/collections/all"
        fonti["negozi"][2]["categorie"][0]["path"] = "damen/kleidung"
    errori = " | ".join(_rotta(cfg, m))
    assert "id mancante o non valido" in errori
    assert "senza percorso" in errori
    assert "iniziare e finire con /" in errori


def test_errori_dei_marketplace(cfg):
    def m(fonti, look):
        fonti["marketplace"][0]["cerca"] = "https://www.ricardo.ch/it/s/"
        fonti["marketplace"][1]["cerca"] = "https://www.tutti.ch/?q={q}"    # ha già `apri`
        fonti["marketplace"][5]["look"] = ["inesistente"]
    errori = " | ".join(_rotta(cfg, m))
    assert "contenere {q}" in errori
    assert "uno solo" in errori
    assert "look 'inesistente' sconosciuto" in errori


def test_errori_dei_look(cfg):
    def m(fonti, look):
        look["look"][0]["colore"] = "marrone"
        look["look"][1]["termini"].append({"t": "skianzug", "p": -5})
        look["penalita"].append({"t": "bikini", "p": 10})
        look["soglie"]["doc"] = 40
    errori = " | ".join(_rotta(cfg, m))
    assert "esadecimale" in errori
    assert "i punti devono essere positivi" in errori
    assert "una penalità deve essere negativa" in errori
    assert "min_score <= ci_sta <= doc" in errori
