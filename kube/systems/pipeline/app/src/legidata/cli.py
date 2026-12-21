import logging
import zipfile
from pathlib import Path

import psycopg
import typer
from lxml import etree

from legidata import an, dila, liaison, pages, textes, unitaires
from legidata.archive import ARCHIVES, ArchiveError, archive_source, make_client, summarize
from legidata.config import get_settings
from legidata.db import connect, init_schema
from legidata.senat import DumpError
from legidata.senat import ingest as ingest_senat
from legidata.sources import SOURCES, get_source

# Projet dbt depuis la racine du repo ; l'image pose DBT_PROJECT_DIR=/app/dbt.
DBT_DIR = "kube/systems/pipeline/app/dbt"

app = typer.Typer(help="Pipeline legidata : sources officielles AN, Sénat, DILA → PostgreSQL.")


@app.callback()
def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@app.command()
def sources() -> None:
    """Liste les sources officielles prises en charge."""
    for source in SOURCES:
        typer.echo(f"{source.name:14} {source.world:10} {source.format:28} {source.url}")


@app.command("db-init")
def db_init() -> None:
    """Crée les schémas raw_* et meta.import_run (idempotent)."""
    with connect(get_settings().database_url) as conn:
        init_schema(conn)
    typer.echo("schémas prêts")


@app.command()
def dbt(
    si_modifie: bool = typer.Option(
        False, "--si-modifie", help="seulement si le projet dbt a changé depuis le dernier passage"
    ),
    project_dir: str = typer.Option(DBT_DIR, envvar="DBT_PROJECT_DIR", help="projet dbt"),
) -> None:
    """Lance `dbt build` (modèles + tests) et le journalise dans meta.dbt_run."""
    with connect(get_settings().database_url) as conn:
        init_schema(conn)
        got = liaison.build(conn, Path(project_dir), "modeles" if si_modifie else "quotidien")
    if isinstance(got, str):
        typer.echo(got)
        return
    if got:
        raise typer.Exit(code=got)


@app.command("dbt-attendre")
def dbt_attendre(
    project_dir: str = typer.Option(DBT_DIR, envvar="DBT_PROJECT_DIR", help="projet dbt"),
) -> None:
    """Attend un build dbt réussi avec ce projet dbt (initContainer de l'API)."""
    liaison.attendre(get_settings().database_url, Path(project_dir))
    typer.echo("marts à jour")


@app.command()
def archive(sources: list[str]) -> None:
    """Télécharge les nouveaux fichiers des sources dans l'archive brute (LEGIDATA_ARCHIVE_DIR)."""
    unknown = [s for s in sources if s not in ARCHIVES]
    if unknown:
        raise typer.BadParameter(f"source(s) inconnue(s) : {', '.join(unknown)}")
    root = get_settings().archive_dir
    failed = []
    with make_client() as client:
        # Une source en échec n'empêche pas d'archiver les suivantes ; le code de sortie le dit.
        for name in sources:
            try:
                counts = summarize(archive_source(name, root, client))
            except ArchiveError as e:
                typer.echo(f"{name:14} ÉCHEC : {e}", err=True)
                failed.append(name)
                continue
            typer.echo(f"{name:14} " + " ".join(f"{k}={v}" for k, v in counts.items()))
    if failed:
        raise typer.Exit(code=1)


@app.command("archive-textes")
def archive_textes(
    budget: int = typer.Option(5 * 3600, help="durée max du passage, en secondes"),
    limite: int = typer.Option(0, help="textes à télécharger au plus (0 : pas de limite)"),
) -> None:
    """Archive le texte des projets et propositions de loi (sites AN et Sénat), lentement."""
    root = get_settings().archive_dir
    try:
        liste = textes.inventaire(root)
    except (ArchiveError, OSError, zipfile.BadZipFile, etree.LxmlError) as e:
        typer.echo(f"inventaire ÉCHEC : {e}", err=True)
        raise typer.Exit(code=1) from None
    if limite:
        archived = [t for t in liste if (root / t.path).exists()]
        liste = archived + [t for t in liste if not (root / t.path).exists()][:limite]
    with make_client() as client:
        got = textes.archive_textes(root, client, liste, budget=budget)
    typer.echo(
        f"textes={len(liste)} nouveaux={got.nouveaux} présents={got.presents}"
        f" absents={got.absents} échecs={got.echecs} restants={got.restants}"
    )
    # Quelques échecs isolés sont retentés au passage suivant ; plus d'échecs que de
    # succès signale un problème de fond (site changé, réseau coupé).
    if got.echecs > got.nouveaux:
        raise typer.Exit(code=1)


@app.command("archive-unitaires")
def archive_unitaires(
    budget: int = typer.Option(50 * 60, help="durée max du passage, en secondes"),
) -> None:
    """Archive un par un les amendements AN des 15e et 16e législatures (zips tronqués)."""
    with make_client() as client:
        got = unitaires.archive_unitaires(get_settings().archive_dir, client, budget=budget)
    if got.occupe:
        typer.echo("un autre passage est en cours : rien fait")
        return
    typer.echo(
        f"listes={got.listes} nouveaux={got.nouveaux} présents={got.presents}"
        f" absents={got.absents} échecs={got.echecs} restants={got.restants}"
        f" interrompu={got.interrompu}"
    )
    # Serveur indisponible (recul épuisé) ou plus d'échecs que de succès : le Job échoue et
    # l'alerte le voit ; le passage suivant reprend où celui-ci s'est arrêté.
    if got.interrompu or got.echecs > got.nouveaux + got.listes:
        raise typer.Exit(code=1)


def ingest_one(conn: psycopg.Connection, source: str, root: Path, full: bool) -> str:
    """Charge une source ; rend le résumé affiché. Lève l'erreur de la source en échec."""
    if source == an.SOURCE:
        got = an.ingest(conn, root, full=full)
        return f"jeux={got.datasets} objets={got.rows} sautés={got.skipped}"
    if source == unitaires.SOURCE:
        charge = unitaires.ingest(conn, root, full=full)
        return f"législatures={charge.legislatures} objets={charge.rows} sautées={charge.skipped}"
    if source in pages.SOURCES:
        count, rows = pages.ingest(conn, source, root)
        return f"pages={count} blocs={rows}"
    if source.startswith("dila-"):
        done = dila.ingest(conn, source, root, full=full)
        return (
            f"archives={done.archives} écrits={done.upserted} supprimés={done.deleted}"
            f" sautées={done.skipped}"
        )
    loaded = ingest_senat(conn, source, root, full=full)
    if loaded is None:
        return "déjà à jour"
    return f"tables={loaded.tables} lignes={loaded.rows}"


@app.command()
def ingest(
    sources: list[str],
    mode: str = typer.Option("incremental", help="full | incremental"),
) -> None:
    """Charge la dernière version archivée de chaque source dans son schéma brut."""
    for source in sources:
        try:
            get_source(source)
        except KeyError:
            raise typer.BadParameter(f"source inconnue : {source}") from None
    if mode not in ("full", "incremental"):
        raise typer.BadParameter(f"mode inconnu : {mode}")
    settings = get_settings()
    failed = []
    with connect(settings.database_url) as conn:
        init_schema(conn)
        # Chaque chargement a sa transaction : un échec garde le chargement précédent.
        for source in sources:
            try:
                summary = ingest_one(conn, source, settings.archive_dir, full=mode == "full")
            except (DumpError, an.AnError, dila.DilaError, pages.PageError, psycopg.Error) as e:
                typer.echo(f"{source:14} ÉCHEC : {e}", err=True)
                failed.append(source)
                continue
            typer.echo(f"{source:14} {summary}")
    if failed:
        raise typer.Exit(code=1)
