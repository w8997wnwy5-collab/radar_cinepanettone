import json

from conftest import capo

from cinepanettone.models import SaluteFonte
from cinepanettone.store import Store


def pezzo(cid, negozio, score=60, titolo=None):
    return capo(titolo or f"Pezzo {cid}", id=f"{negozio}:{cid}", fonte_id=negozio, fonte=negozio,
                score=score, livello="ci_sta", look=["sci"])


def test_primo_giro_non_conta_tutto_come_nuovo(tmp_path):
    s = Store(tmp_path / "capi.json").load()
    esito = s.merge([pezzo(1, "a"), pezzo(2, "b")], {"a", "b"}, {"a", "b"})
    assert esito == {"nuovi": 2, "tolti": 0, "totale": 2, "primo_giro": 1}
    assert s.dati["primo_giro_il"]
    assert s.dati["giorni"][-1]["nuovi"] == 0      # nel registro il primo giro vale zero


def test_venduti_escono_e_visto_il_resta(tmp_path):
    s = Store(tmp_path / "capi.json").load()
    s.merge([pezzo(1, "a"), pezzo(2, "a")], {"a"}, {"a"})
    for r in s.dati["capi"]:
        if r["id"] == "a:1":
            r["visto_il"] = "2026-12-01T08:00:00Z"

    esito = s.merge([pezzo(1, "a"), pezzo(3, "a")], {"a"}, {"a"})
    per_id = {r["id"]: r for r in s.dati["capi"]}
    assert set(per_id) == {"a:1", "a:3"}            # a:2 è stato venduto
    assert esito["nuovi"] == 1 and esito["tolti"] == 1
    assert per_id["a:1"]["visto_il"] == "2026-12-01T08:00:00Z"
    assert s.dati["giorni"][-1]["venduti"] == 1


def test_negozio_che_non_risponde_tiene_la_vetrina(tmp_path):
    s = Store(tmp_path / "capi.json").load()
    s.merge([pezzo(1, "a"), pezzo(2, "b")], {"a", "b"}, {"a", "b"})
    esito = s.merge([pezzo(1, "a")], {"a"}, {"a", "b"})     # "b" oggi non ha risposto
    assert {r["id"] for r in s.dati["capi"]} == {"a:1", "b:2"}
    assert esito["tolti"] == 0


def test_negozio_tolto_dalla_configurazione_sparisce(tmp_path):
    s = Store(tmp_path / "capi.json").load()
    s.merge([pezzo(1, "a"), pezzo(2, "b")], {"a", "b"}, {"a", "b"})
    s.merge([pezzo(1, "a")], {"a"}, {"a"})
    assert {r["id"] for r in s.dati["capi"]} == {"a:1"}


def test_ordine_per_punteggio_e_salvataggio(tmp_path):
    p = tmp_path / "data" / "capi.json"
    s = Store(p).load()
    s.merge([pezzo(1, "a", 40), pezzo(2, "a", 90), pezzo(3, "a", 60)], {"a"}, {"a"})
    s.save()
    dati = json.loads(p.read_text(encoding="utf-8"))
    assert [r["score"] for r in dati["capi"]] == [90, 60, 40]
    assert Store(p).load().capi[0].id == "a:2"


def test_archivio_rovinato_non_ferma_il_giro(tmp_path):
    p = tmp_path / "capi.json"
    p.write_text("{ non è json", encoding="utf-8")
    s = Store(p).load()
    assert s.capi == []
    s.merge([pezzo(1, "a")], {"a"}, {"a"})
    assert len(s.capi) == 1


def test_salute_conserva_l_ultimo_successo(tmp_path):
    s = Store(tmp_path / "capi.json").load()
    ok = SaluteFonte(id="a", nome="A", tipo="shopify", url="https://a.invalid", ok=True, stato="ok",
                     controllato_il="2026-12-09T05:17:00Z", ultimo_ok="2026-12-09T05:17:00Z")
    s.update_health([ok])
    ko = SaluteFonte(id="a", nome="A", tipo="shopify", url="https://a.invalid", ok=False,
                     stato="HTTP 503", controllato_il="2026-12-10T05:17:00Z")
    s.update_health([ko])
    assert s.dati["fonti"]["a"]["ok"] is False
    assert s.dati["fonti"]["a"]["ultimo_ok"] == "2026-12-09T05:17:00Z"
    assert s.prune_health({"b"}) == ["a"]
    assert s.dati["fonti"] == {}
