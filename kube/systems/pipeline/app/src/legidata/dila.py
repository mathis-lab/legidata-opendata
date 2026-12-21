"""Chargement des fonds DILA (LEGI, JORF, DOLE) dans raw_dila.document, tels que publiés.

Un fonds = un dump global (`Freemium_<fonds>_global_<date>.tar.gz`) puis des deltas
(`<FONDS>_<date>.tar.gz`), chacun contenant des fichiers XML (un par article, version de
texte, section…) et, pour les deltas, `liste_suppression_<fonds>.dat`. On rejoue l'archive
dans l'ordre : le global remplace tout le fonds, chaque delta ajoute ou remplace ses fichiers
puis supprime ceux de sa liste. Une ligne par fichier, clé = son chemin dans l'arborescence
DILA (sans le dossier daté des deltas), contenu XML d'origine en texte (dbt le caste en xml).
"""

import logging
import re
import tarfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import psycopg

from legidata.archive import ARCHIVES, DilaFonds
from legidata.db import copy_in

log = logging.getLogger(__name__)

DDL = """
CREATE TABLE IF NOT EXISTS raw_dila.document (
    fonds   text NOT NULL,  -- legi | jorf | dole
    path    text NOT NULL,  -- ex. legi/global/code_et_TNC_en_vigueur/.../LEGIARTI000006419281.xml
    id      text NOT NULL,  -- nom du fichier sans .xml (LEGIARTI…, JORFTEXT…)
    kind    text NOT NULL,  -- dossier parent : article, version, struct, section_ta…
    xml     text NOT NULL,
    archive text NOT NULL,  -- dernier tar.gz qui a écrit le fichier
    PRIMARY KEY (fonds, path)
);
CREATE INDEX IF NOT EXISTS document_id_idx ON raw_dila.document (id);
"""

ARCHIVE_DATE = re.compile(r"(\d{8}-\d{6})\.tar\.gz$")
DELTA_DIR = re.compile(r"^\d{8}-\d{6}/")


class DilaError(RuntimeError):
    """Archive DILA illisible ou d'une forme inattendue."""


@dataclass(frozen=True, slots=True)
class Loaded:
    archives: int
    upserted: int
    deleted: int
    skipped: int


def fonds_of(source: str) -> DilaFonds:
    archive = ARCHIVES.get(source)
    if not isinstance(archive, DilaFonds):
        raise KeyError(source)
    return archive


def is_global(path: Path) -> bool:
    return "_global_" in path.name


def date_of(path: Path) -> str:
    match = ARCHIVE_DATE.search(path.name)
    if not match:
        raise DilaError(f"date illisible : {path.name}")
    return match[1]


def to_replay(root: Path, source: str) -> list[Path]:
    """Le dernier dump global puis ses deltas, dans l'ordre (les deltas antérieurs au global
    y sont déjà)."""
    directory = root / fonds_of(source).prefix
    files = (
        sorted(p for p in directory.glob("*.tar.gz") if p.is_file()) if directory.is_dir() else []
    )
    globals_ = sorted((p for p in files if is_global(p)), key=date_of)
    if not globals_:
        raise DilaError(f"aucun dump global dans {directory}")
    base = globals_[-1]
    deltas = sorted(
        (p for p in files if not is_global(p) and date_of(p) > date_of(base)), key=date_of
    )
    return [base, *deltas]


def normalize(name: str) -> str:
    return DELTA_DIR.sub("", name.lstrip("./"))


def members(path: Path) -> Iterator[tuple[str, bytes]]:
    """(chemin normalisé, contenu) des fichiers du tar.gz, lu en flux."""
    with tarfile.open(path, mode="r|gz") as tar:
        yield from members_of(tar)


def members_of(tar: tarfile.TarFile) -> Iterator[tuple[str, bytes]]:
    for info in tar:
        # TarFile garde chaque TarInfo lu (tar.members), même en flux : sur un dump global
        # (des millions de fichiers), c'est cette liste qui remplissait la mémoire.
        tar.members = []  # type: ignore[attr-defined]  # attribut réel, absent des stubs
        if not info.isfile():
            continue
        stream = tar.extractfile(info)
        if stream is None:
            continue
        yield normalize(info.name), stream.read()


def kind_of(path: str) -> str:
    parent = PurePosixPath(path).parent
    # Les articles sont rangés sous .../article/LEGI/ARTI/00/00/... : le premier dossier
    # nommé en minuscules en remontant donne la nature.
    for part in reversed(parent.parts):
        if part.islower() and not part.isdigit():
            return part
    return parent.name


def apply_archive(conn: psycopg.Connection, fonds: str, root: Path, path: Path) -> tuple[int, int]:
    """Rejoue un tar.gz dans la transaction courante : (fichiers écrits, supprimés)."""
    archive = str(path.relative_to(root))
    if is_global(path):
        conn.execute("DELETE FROM raw_dila.document WHERE fonds = %s", (fonds,))
    conn.execute(
        "CREATE TEMP TABLE IF NOT EXISTS dila_load"
        " (path text, id text, kind text, xml text) ON COMMIT DROP"
    )
    conn.execute("TRUNCATE dila_load")
    deletions: list[str] = []
    written = 0
    with (
        conn.cursor() as cur,
        copy_in(cur, "COPY dila_load (path, id, kind, xml) FROM STDIN") as copy,
    ):
        for name, data in members(path):
            if name.endswith(".dat") and "liste_suppression" in name:
                deletions += [
                    line.strip() for line in data.decode("utf-8").splitlines() if line.strip()
                ]
            elif name.endswith(".xml"):
                file = PurePosixPath(name)
                copy.write_row((name, file.stem, kind_of(name), data.decode("utf-8")))
                written += 1
    conn.execute(
        "INSERT INTO raw_dila.document (fonds, path, id, kind, xml, archive)"
        " SELECT %s, path, id, kind, xml, %s FROM dila_load"
        " ON CONFLICT (fonds, path) DO UPDATE"
        " SET id = EXCLUDED.id, kind = EXCLUDED.kind, xml = EXCLUDED.xml,"
        " archive = EXCLUDED.archive",
        (fonds, archive),
    )
    deleted = 0
    if deletions:
        # La liste donne les chemins sans extension, depuis la racine du fonds.
        paths = [normalize(d) + ".xml" for d in deletions]
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM raw_dila.document WHERE fonds = %s AND path = ANY(%s)",
                (fonds, paths),
            )
            deleted = cur.rowcount
    log.info("%s : %d fichiers écrits, %d supprimés", archive, written, deleted)
    return written, deleted


def ingest(conn: psycopg.Connection, source: str, root: Path, full: bool) -> Loaded:
    """Rejoue le dernier global et ses deltas ; une transaction et un passage par tar.gz.

    En incrémental, on reprend après le dernier tar.gz chargé avec succès (si le global n'a
    pas changé). En `full`, ou si un nouveau global est apparu, on repart du global.
    S'arrête au premier échec : un delta ne s'applique que sur l'état qui le précède.
    """
    fonds = fonds_of(source).prefix.removeprefix("dila/")
    conn.execute(DDL)
    conn.commit()
    replay = to_replay(root, source)
    loaded = set() if full else loaded_archives(conn, source, str(replay[0].relative_to(root)))
    archives = upserted = deleted = skipped = 0
    for path in replay:
        archive = str(path.relative_to(root))
        if archive in loaded:
            skipped += 1
            continue
        row = conn.execute(
            "INSERT INTO meta.import_run (source, mode, archive) VALUES (%s, %s, %s) RETURNING id",
            (source, "full" if is_global(path) else "incremental", archive),
        ).fetchone()
        assert row
        run_id = row[0]
        conn.commit()
        try:
            written, removed = apply_archive(conn, fonds, root, path)
            conn.execute(
                "UPDATE meta.import_run SET status = 'succeeded', finished_at = now(),"
                " rows_loaded = %s WHERE id = %s",
                (written, run_id),
            )
            conn.commit()
        except (psycopg.Error, tarfile.TarError, UnicodeDecodeError, OSError) as e:
            conn.rollback()
            conn.execute(
                "UPDATE meta.import_run SET status = 'failed', finished_at = now(), error = %s"
                " WHERE id = %s",
                (str(e)[:2000], run_id),
            )
            conn.commit()
            raise DilaError(f"{archive} : {e}") from e
        archives += 1
        upserted += written
        deleted += removed
    return Loaded(archives, upserted, deleted, skipped)


def loaded_archives(conn: psycopg.Connection, source: str, base: str) -> set[str]:
    """Tar.gz chargés avec succès depuis le dernier chargement réussi du global `base`.

    Vide si ce global n'a jamais été chargé : tout est à rejouer.
    """
    rows = conn.execute(
        "WITH base AS ("
        "  SELECT max(started_at) AS at FROM meta.import_run"
        "  WHERE source = %(source)s AND archive = %(base)s AND status = 'succeeded')"
        " SELECT archive FROM meta.import_run, base"
        " WHERE source = %(source)s AND status = 'succeeded' AND started_at >= base.at",
        {"source": source, "base": base},
    ).fetchall()
    return {r[0] for r in rows}
