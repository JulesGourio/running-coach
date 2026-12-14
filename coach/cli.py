from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from coach.athletes import MAIN, UnknownAthlete, create, listing, open_athlete
from coach.sources import coros
from coach.sources.coros_base import describe


def _db():
    """Settings and database of the athlete named by --athlete (or COACH_ATHLETE)."""
    return open_athlete()


async def _probe(interactive: bool) -> None:
    s, _ = open_athlete()
    async with coros.client(s, interactive=interactive) as c:
        names = await c.tool_names()
    print(f"Connexion COROS officielle OK : {len(names)} outils disponibles.")
    print(", ".join(sorted(names)))


def cmd_login(_: argparse.Namespace) -> None:
    try:
        asyncio.run(_probe(interactive=True))
    except Exception as e:  # noqa: BLE001 - surface any OAuth/transport failure to the user
        print(f"\nÉchec de la connexion officielle COROS : {describe(e)}")
        print("Solution de repli : renseigne COROS_EMAIL et COROS_PASSWORD dans .env puis lance "
              "`uv run coach sync --source web`, ou importe des fichiers avec `uv run coach import-fit <dossier>`.")
        sys.exit(1)


def cmd_probe(_: argparse.Namespace) -> None:
    try:
        asyncio.run(_probe(interactive=False))
    except Exception as e:  # noqa: BLE001
        print(describe(e))
        sys.exit(1)


def cmd_history(ns: argparse.Namespace) -> None:
    from coach.sync import sync_history
    s, db = _db()
    try:
        asyncio.run(sync_history(s, db, days=ns.days))
    except Exception as e:  # noqa: BLE001
        print(f"Historique COROS impossible : {describe(e)}")
        sys.exit(1)


def cmd_sync(ns: argparse.Namespace) -> None:
    from coach.sync import analyze, sync_mcp, sync_web
    s, db = _db()
    source = ns.source
    if source in ("auto", "mcp"):
        try:
            asyncio.run(sync_mcp(s, db, days=ns.days, max_fit=ns.max_fit, interactive=True))
        except Exception as e:  # noqa: BLE001
            if source == "mcp" or not (s.coros_email and s.coros_password):
                print(f"Synchronisation COROS officielle impossible : {describe(e)}")
                if source == "auto":
                    print("Renseigne COROS_EMAIL / COROS_PASSWORD dans .env pour essayer l'API non officielle.")
                sys.exit(1)
            print(f"Connexion officielle impossible ({describe(e)}) : essai avec l'API non officielle.")
            source = "web"
    if source == "web":
        sync_web(s, db, days=ns.days, max_fit=ns.max_fit)
    analyze(s, db)


def cmd_import(ns: argparse.Namespace) -> None:
    from coach.sources.fit_folder import import_folder
    from coach.sync import analyze
    s, db = _db()
    labels = import_folder(Path(ns.folder), db, s.fit_dir)
    print(f"{len(labels)} fichier{'s' if len(labels) > 1 else ''} importé{'s' if len(labels) > 1 else ''}.")
    analyze(s, db)


def cmd_analyze(ns: argparse.Namespace) -> None:
    from coach.sync import analyze
    s, db = _db()
    analyze(s, db, force=ns.force)


def cmd_status(_: argparse.Namespace) -> None:
    from coach import service
    s, db = _db()
    r = service.readiness_today(db, s)
    score = f"{r['score']}/100" if r["score"] is not None else "score indisponible"
    print(f"Forme du jour : {r['level']} ({score})")
    for x in r["reasons"]:
        print(f"  - {x}")
    if r.get("advice"):
        print(f"Conseil : {r['advice']}")
    for x in service.sessions(db, 10)[:5]:
        print(f"{x['date']}  {x['headline'] or x['name']}")


def cmd_app(ns: argparse.Namespace) -> None:
    import threading
    import webbrowser

    import uvicorn
    url = f"http://127.0.0.1:{ns.port}"
    if not ns.no_browser:
        threading.Timer(1.2, webbrowser.open, (url,)).start()
    print(f"Running Coach : {url} (Ctrl+C pour arrêter)")
    uvicorn.run("coach.api:app", host="127.0.0.1", port=ns.port, log_level="warning")


def cmd_export(ns: argparse.Namespace) -> None:
    from coach.transfer import export_archive
    r = export_archive(Path(ns.file))
    print(f"{r['file']} : {r['athletes']} athlète(s), {r['activities']} séances, {r['fit']} fichiers FIT.")
    print("Copie-le sur le téléphone, puis Réglages → Importer une archive.")


def cmd_import_archive(ns: argparse.Namespace) -> None:
    from coach.transfer import import_archive
    try:
        r = import_archive(Path(ns.file))
    except (ValueError, OSError) as e:
        sys.exit(f"Import impossible : {e}")
    print(f"{r['athletes']} athlète(s), {r['activities']} séances, {r['fit']} fichiers FIT. Les anciennes bases sont gardées à côté.")


def cmd_athletes(ns: argparse.Namespace) -> None:
    if ns.add:
        print(f"Athlète créé : {create(ns.add)}")
    for a in listing():
        print(f"{a['slug']:<24} {a['name']}")


def main() -> None:
    # Windows opens stdout/stderr in the legacy console codepage by default, which mangles accented
    # characters in this French-language CLI; force UTF-8 so `coach status` etc. print correctly.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except ValueError:
                pass
    p = argparse.ArgumentParser(prog="coach", description="Coach de course à pied branché sur COROS")
    p.add_argument("--athlete", metavar="NOM", help=f"athlète concerné, tel que listé par « coach athletes » (par défaut : {MAIN})")
    sub = p.add_subparsers(required=True)
    sub.add_parser("login", help="Connexion au serveur officiel COROS (ouvre le navigateur)").set_defaults(fn=cmd_login)
    sub.add_parser("probe", help="Vérifie la connexion COROS officielle").set_defaults(fn=cmd_probe)
    sp = sub.add_parser("sync", help="Récupère les données COROS et analyse les nouvelles séances")
    sp.add_argument("--days", type=int, default=30)
    sp.add_argument("--max-fit", type=int, default=15, help="Nombre maximum de fichiers FIT à télécharger")
    sp.add_argument("--source", choices=["auto", "mcp", "web"], default="auto")
    sp.set_defaults(fn=cmd_sync)
    hp = sub.add_parser("history", help="Récupère l'historique long (séances résumées et sommeil, sans fichiers FIT)")
    hp.add_argument("--days", type=int, default=365)
    hp.set_defaults(fn=cmd_history)
    ip = sub.add_parser("import-fit", help="Importe des fichiers .fit depuis un dossier")
    ip.add_argument("folder")
    ip.set_defaults(fn=cmd_import)
    ap = sub.add_parser("analyze", help="Recalcule les analyses")
    ap.add_argument("--force", action="store_true")
    ap.set_defaults(fn=cmd_analyze)
    sub.add_parser("status", help="Forme du jour et dernières séances").set_defaults(fn=cmd_status)
    for name in ("app", "dashboard"):  # dashboard: the former name
        dp = sub.add_parser(name, help="Lance l'application dans le navigateur")
        dp.add_argument("--port", type=int, default=8501)
        dp.add_argument("--no-browser", action="store_true", help="N'ouvre pas le navigateur")
        dp.set_defaults(fn=cmd_app)
    ep = sub.add_parser("export", help="Écrit toutes les données dans une archive, pour le téléphone")
    ep.add_argument("file", nargs="?", default="carnet-de-course.zip")
    ep.set_defaults(fn=cmd_export)
    ia = sub.add_parser("import-archive", help="Remplace les données par celles d'une archive (venue du téléphone)")
    ia.add_argument("file")
    ia.set_defaults(fn=cmd_import_archive)
    at = sub.add_parser("athletes", help="Liste les athlètes, ou en ajoute un")
    at.add_argument("--add", metavar="PRÉNOM")
    at.set_defaults(fn=cmd_athletes)
    ns = p.parse_args()
    if ns.athlete:
        os.environ["COACH_ATHLETE"] = ns.athlete
    try:
        ns.fn(ns)
    except UnknownAthlete as e:
        sys.exit(f"{e.args[0]}. Liste : uv run coach athletes")


if __name__ == "__main__":
    main()
