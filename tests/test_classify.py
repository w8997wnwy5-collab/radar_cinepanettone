from conftest import capo

from cinepanettone.classify import classify, classify_all, normalizza, pattern


# ---------------------------------------------------------------------------
# testo e termini
# ---------------------------------------------------------------------------

def test_normalizza_toglie_accenti_e_punteggiatura():
    assert normalizza("Après-Ski") == "apres ski"
    assert normalizza("80's Look") == "80s look"
    assert normalizza("Größe: M") == "grosse m"
    assert normalizza("HERMÈS  Piumino") == "hermes piumino"


def test_parola_intera_senza_asterisco():
    assert pattern("ski").search(normalizza("Skianzug ski rot"))
    assert not pattern("ski").search(normalizza("Skinny Jeans"))


def test_asterisco_dentro_e_fuori():
    assert pattern("*pelz*").search(normalizza("Kunstpelzmantel braun"))
    assert pattern("norweger*").search(normalizza("Norwegerpullover"))
    assert pattern("russenm*tze").search(normalizza("Russenmütze"))
    assert pattern("russenm*tze").search(normalizza("Russenmuetze"))
    assert not pattern("norweger*").search(normalizza("Pullover Norway"))


# ---------------------------------------------------------------------------
# punteggio con le regole vere di config/look.yaml
# ---------------------------------------------------------------------------

def test_tuta_da_sci_anni_80_e_cortina_doc(cfg):
    c = classify(capo("Skianzug, rot, Ellesse, S/M", etichette=["80s"]), cfg)
    assert c is not None
    assert c.look[0] == "sci"
    assert c.livello == "doc"
    assert c.score >= cfg.soglie["doc"]
    assert "ellesse" in c.match


def test_moncler_vale_come_piumino_e_come_marca(cfg):
    c = classify(capo("MONCLER Daunenjacke schwarz", marca="Moncler"), cfg)
    assert c is not None
    assert c.look[0] == "piumino"
    assert c.punti["marche"] > 0


def test_senza_look_non_entra_anche_se_vintage(cfg):
    assert classify(capo("T-Shirt, weiss, M", etichette=["80s", "vintage"]), cfg) is None


def test_fuchsia_non_e_una_volpe(cfg):
    c = classify(capo("Kleid, Langarm, fuchsia, M"), cfg)
    assert c is None or "pellicce" not in c.look


def test_fellberg_non_e_una_pelliccia(cfg):
    c = classify(capo("MONCLER Fellberg Daunen-Skijacke", marca="Moncler"), cfg)
    assert c is not None
    assert "pellicce" not in c.look


def test_esclusi_anche_se_parlano_di_pelliccia(cfg):
    assert classify(capo("Wandbehang Makramee, Kunstpelz-Optik"), cfg) is None
    assert classify(capo("Kinder Skianzug, rot, 98"), cfg) is None


def test_anno_nella_descrizione_non_conta(cfg):
    """I numeri degli anni valgono solo nel titolo: 'Lagerfeld, arrivato nel 1983' non è un capo del 1983."""
    senza = classify(capo("CHANEL Sequin Top Black", etichette=["festive"]), cfg)
    con = classify(capo("CHANEL Sequin Top Black", etichette=["festive"],
                        dettagli="Lagerfeld, arrivato nel 1983, ha rinnovato la maison."), cfg)
    assert senza is not None and con is not None
    assert con.punti["epoca"] == senza.punti["epoca"]


def test_vintage_nella_descrizione_conta(cfg):
    senza = classify(capo("Skianzug, blau, M"), cfg)
    con = classify(capo("Skianzug, blau, M", dettagli="Original Vintage aus den 80ern"), cfg)
    assert con.punti["epoca"] > senza.punti["epoca"]


def test_penalita_per_estate(cfg):
    normale = classify(capo("Paillettenkleid gold"), cfg)
    estivo = classify(capo("Paillettenkleid gold Sommer"), cfg)
    assert normale is not None
    assert estivo is None or estivo.score < normale.score


def test_punteggio_limitato_e_spiegato(cfg):
    c = classify(capo("Jet Set Skianzug 80er neon pink Colmar Ellesse Fila vintage retro"), cfg)
    assert 0 <= c.score <= 100
    assert c.punti["look"] <= cfg.tetti["look"]
    assert c.punti["epoca"] <= cfg.tetti["epoca"]
    assert c.punti["marche"] <= cfg.tetti["marche"]
    assert c.punti["colori"] <= cfg.tetti["colori"]
    assert 0 < len(c.match) <= 8


def test_classify_all_filtra_e_ordina(cfg):
    capi = [
        capo("T-Shirt, weiss, M"),
        capo("Pelzmantel"),
        capo("Skianzug, rot, Ellesse, S/M", etichette=["80s"]),
    ]
    tenuti = classify_all(capi, cfg)
    assert [c.titolo for c in tenuti][0] == "Skianzug, rot, Ellesse, S/M"
    assert all(c.score >= cfg.soglie["min_score"] for c in tenuti)
    assert "T-Shirt, weiss, M" not in [c.titolo for c in tenuti]
