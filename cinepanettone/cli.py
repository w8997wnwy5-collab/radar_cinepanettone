"""Comandi del radar: update, render, validate, stats, serve."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import __version__
from .classify import classify_all
from .config import load_config
from .fetch import fetch_all
from .render import build_payload, write_outputs
from .store import Store

log = logging.getLogger("cinepanettone")


def _store(root: Path) -> Store:
    return Store(root / "data" / "capi.json").load()


def _scrivi(cfg, store: Store) -> None:
    payload = build_payload(cfg, store.capi, store.dati.get("fonti", {}), store.dati)
    for p in write_outputs(cfg, payload):
        log.info("scritto %s", p.relative_to(cfg.root))


def cmd_update(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    errori = cfg.validate()
    if errori:
        for e in errori:
            log.error("configurazione: %s", e)
        return 2

    negozi = cfg.negozi
    if args.only:
        richiesti = set(args.only)
        negozi = [n for n in negozi if n["id"] in richiesti]
        if not negozi:
            log.error("nessun negozio corrisponde a %s", ", ".join(sorted(richiesti)))
            return 2

    fixtures = Path(args.fixtures).resolve() if args.fixtures else None
    log.info("lettura di %d negozi%s", len(negozi), " (fixture offline)" if fixtures else "")
    grezzi, salute = fetch_all(negozi, cfg.cortesia, fixtures=fixtures)

    tenuti = classify_all(grezzi, cfg)
    per_negozio: dict[str, int] = {}
    for c in tenuti:
        per_negozio[c.fonte_id] = per_negozio.get(c.fonte_id, 0) + 1
    for s in salute:
        s.tenuti = per_negozio.get(s.id, 0)
        if not s.ok:
            log.warning("negozio non disponibile: %s (%s)", s.nome, s.stato)
    letti_ok = {s.id for s in salute if s.ok}
    log.info("negozi letti: %d/%d - pezzi disponibili: %d - in stile: %d",
             len(letti_ok), len(salute), len(grezzi), len(tenuti))

    if args.dry_run:
        for c in tenuti[:15]:
            log.info("  %3d %-6s %s · %s", c.score, c.livello, c.fonte, c.titolo)
        log.info("dry-run: nessun file scritto")
        return 0

    store = _store(cfg.root)
    esito = store.merge(tenuti, letti_ok, {n["id"] for n in cfg.negozi})
    store.update_health(salute)
    store.prune_health({n["id"] for n in cfg.negozi})
    if esito["primo_giro"]:
        log.info("primo giro: %d pezzi in vetrina", esito["totale"])
    else:
        log.info("vetrina: %d nuovi, %d usciti (venduti o non più in stile), %d in totale",
                 esito["nuovi"], esito["tolti"], esito["totale"])
    store.save()
    _scrivi(cfg, store)

    if not letti_ok:
        log.error("nessun negozio raggiungibile: controllare la rete o config/fonti.yaml")
        return 1
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    """Rigenera la pagina dall'archivio, riapplicando config/look.yaml, senza rete."""
    cfg = load_config(args.root)
    errori = cfg.validate()
    if errori:
        for e in errori:
            log.error("configurazione: %s", e)
        return 2
    store = _store(cfg.root)
    usciti = store.reclassify(cfg)
    if usciti:
        log.info("con le regole attuali %d pezzi escono dalla vetrina", usciti)
    store.save()
    _scrivi(cfg, store)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    errori = cfg.validate()
    for e in errori:
        log.error("%s", e)
    if errori:
        return 2
    log.info("configurazione valida: %d negozi, %d marketplace, %d look",
             len(cfg.negozi), len(cfg.marketplace), len(cfg.look))
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = load_config(args.root)
    store = _store(cfg.root)
    payload = build_payload(cfg, store.capi, store.dati.get("fonti", {}), store.dati)
    print(json.dumps(payload["stats"], ensure_ascii=False, indent=2))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Serve docs/ in locale: la pagina legge i dati con fetch(), da file:// non può."""
    import functools
    import http.server
    import socketserver

    cfg = load_config(args.root)
    docs = cfg.root / "docs"
    if not (docs / "index.html").exists():
        log.error("docs/index.html non esiste: lanciare prima `python -m cinepanettone update`")
        return 1
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(docs))
    with socketserver.TCPServer(("", args.port), handler) as httpd:
        log.info("pagina su http://localhost:%d  (Ctrl+C per uscire)", args.port)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            log.info("chiuso")
    return 0


def build_parser() -> argparse.ArgumentParser:
    comuni = argparse.ArgumentParser(add_help=False)
    comuni.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS,
                        help="log di dettaglio")
    comuni.add_argument("--root", default=argparse.SUPPRESS,
                        help="radice del progetto (default: .)")

    p = argparse.ArgumentParser(
        prog="cinepanettone", parents=[comuni],
        description="Radar dei capi in stile cinepanettone nei negozi svizzeri.")
    p.add_argument("--version", action="version", version=f"cinepanettone {__version__}")
    sub = p.add_subparsers(dest="comando", required=True)

    u = sub.add_parser("update", parents=[comuni], help="legge i negozi, classifica, rigenera la pagina")
    u.add_argument("--dry-run", action="store_true", help="non scrive nulla su disco")
    u.add_argument("--only", nargs="+", metavar="ID", help="limita a questi negozi")
    u.add_argument("--fixtures", metavar="DIR",
                   help="legge i cataloghi da DIR/<id>.json invece che dalla rete")
    u.set_defaults(func=cmd_update)

    r = sub.add_parser("render", parents=[comuni], help="rigenera la pagina dall'archivio, senza rete")
    r.set_defaults(func=cmd_render)

    v = sub.add_parser("validate", parents=[comuni], help="controlla config/*.yaml")
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("stats", parents=[comuni], help="numeri della vetrina in JSON")
    s.set_defaults(func=cmd_stats)

    sv = sub.add_parser("serve", parents=[comuni], help="apre la pagina su http://localhost")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not hasattr(args, "verbose"):
        args.verbose = False
    if not hasattr(args, "root"):
        args.root = "."
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)-7s %(name)s: %(message)s")
    if not args.verbose:
        logging.getLogger("urllib3").setLevel(logging.WARNING)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
