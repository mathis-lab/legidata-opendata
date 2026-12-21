"""Chargement de l'open data AN dans raw_an.document, tel que publié.

Chaque zip archivé (un jeu par législature : dossiers, amendements, scrutins, acteurs…) est
découpé en objets : un objet AN est l'élément le plus haut qui porte un `<uid>` (dossier,
acteur, scrutin, amendement…). Selon la législature, un zip contient un fichier XML par objet
ou un seul gros fichier : le découpage en flux (lxml.iterparse) traite les deux cas et ne
garde jamais un gros fichier en mémoire. Chaque objet devient une ligne, XML d'origine compris
(colonne `xml`, lue par dbt avec xpath()). Les jeux publiés seulement en JSON donnent une
ligne par fichier (colonne `json`).
"""

import json
import logging
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import psycopg
from lxml import etree

from legidata.archive import versions
from legidata.db import copy_in

log = logging.getLogger(__name__)

SOURCE = "an"
PREFIX = "an"

DDL = """
CREATE TABLE IF NOT EXISTS raw_an.document (
    archive     text    NOT NULL,  -- chemin du zip dans l'archive brute
    legislature integer NOT NULL,
    dataset     text    NOT NULL,  -- chemin du jeu sur le site, ex. loi/dossiers_legislatifs/...
    member      text    NOT NULL,  -- fichier dans le zip
    uid         text,
    tag         text    NOT NULL,  -- élément XML de l'objet (acteur, scrutin…) ou clé JSON
    xml         xml,
    json        jsonb
);
CREATE INDEX IF NOT EXISTS document_dataset_idx ON raw_an.document (dataset);
CREATE INDEX IF NOT EXISTS document_tag_uid_idx ON raw_an.document (tag, uid);
"""


class AnError(RuntimeError):
    """Zip AN illisible ou d'une forme inattendue."""


@dataclass(frozen=True, slots=True)
class Dataset:
    legislature: int
    stem: str  # loi/dossiers_legislatifs/Dossiers_Legislatifs
    fmt: str  # xml | json
    path: Path  # dernière version archivée


@dataclass(frozen=True, slots=True)
class Obj:
    uid: str | None
    tag: str
    xml: bytes | None = None
    json: str | None = None


def local(tag: str) -> str:
    return str(etree.QName(tag).localname)


def datasets(root: Path) -> list[Dataset]:
    """Dernière version de chaque jeu archivé : an/<lég.>/<chemin>/<format>/<version>."""
    base = root / PREFIX
    found = []
    for fmt_dir in sorted(base.glob("*/**/xml")) + sorted(base.glob("*/**/json")):
        if not fmt_dir.is_dir():
            continue
        latest = versions(fmt_dir)
        if not latest:
            continue
        rel = fmt_dir.relative_to(base)
        legislature, *stem = rel.parts[:-1]
        found.append(Dataset(int(legislature), "/".join(stem), rel.parts[-1], latest[-1]))
    return sorted(found, key=lambda d: (d.legislature, d.stem))


def split_xml(stream: IO[bytes]) -> Iterator[Obj]:
    """Objets d'un fichier XML : les éléments les plus hauts qui ont un enfant <uid>."""
    marked: set[etree._Element] = set()
    for event, elem in etree.iterparse(stream, events=("end",), huge_tree=True):
        assert event == "end"
        if local(elem.tag) == "uid":
            parent = elem.getparent()
            if parent is not None and not any(a in marked for a in parent.iterancestors()):
                marked.add(parent)
        elif elem in marked:
            marked.discard(elem)
            uid = next((c.text for c in elem if local(c.tag) == "uid"), None)
            yield Obj(uid=uid, tag=local(elem.tag), xml=etree.tostring(elem, encoding="UTF-8"))
            # Libère l'objet et ses frères déjà traités : mémoire bornée sur un gros fichier.
            elem.clear()
            parent = elem.getparent()
            if parent is not None:
                while elem.getprevious() is not None:
                    del parent[0]


def split_json(stream: IO[bytes]) -> Iterator[Obj]:
    """Un fichier JSON AN = un objet, enveloppé dans sa clé : {"acteur": {...}}."""
    data = json.load(stream)
    tag = next(iter(data)) if isinstance(data, dict) and len(data) == 1 else "document"
    inner = data[tag] if tag != "document" else data
    uid = inner.get("uid") if isinstance(inner, dict) else None
    yield Obj(uid=uid if isinstance(uid, str) else None, tag=tag, json=json.dumps(data))


def objects(path: Path, fmt: str) -> Iterator[tuple[str, Obj]]:
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            if member.is_dir() or not member.filename.endswith(f".{fmt}"):
                continue
            with archive.open(member) as stream:
                split = split_xml if fmt == "xml" else split_json
                for obj in split(stream):
                    yield member.filename, obj


def load_dataset(conn: psycopg.Connection, root: Path, dataset: Dataset) -> int:
    """Remplace les lignes du jeu par la version archivée (une transaction ; à valider)."""
    archive = str(dataset.path.relative_to(root))
    conn.execute(
        "DELETE FROM raw_an.document WHERE legislature = %s AND dataset = %s",
        (dataset.legislature, dataset.stem),
    )
    rows = 0
    with (
        conn.cursor() as cur,
        copy_in(
            cur,
            "COPY raw_an.document (archive, legislature, dataset, member, uid, tag, xml, json)"
            " FROM STDIN",
        ) as copy,
    ):
        for member, obj in objects(dataset.path, dataset.fmt):
            xml = obj.xml.decode("utf-8") if obj.xml is not None else None
            copy.write_row(
                (
                    archive,
                    dataset.legislature,
                    dataset.stem,
                    member,
                    obj.uid,
                    obj.tag,
                    xml,
                    obj.json,
                )
            )
            rows += 1
    if rows == 0:
        raise AnError(f"aucun objet dans {archive}")
    log.info("raw_an.document %s (%se) : %d objets", dataset.stem, dataset.legislature, rows)
    return rows


@dataclass(frozen=True, slots=True)
class Loaded:
    datasets: int
    rows: int
    skipped: int


def ingest(conn: psycopg.Connection, root: Path, full: bool) -> Loaded:
    """Charge la dernière version de chaque jeu ; un passage meta.import_run par jeu.

    En incrémental, un zip déjà chargé avec succès est sauté. Un jeu en échec garde son
    chargement précédent et n'empêche pas les suivants ; l'erreur est relevée à la fin.
    """
    conn.execute(DDL)
    conn.commit()
    found = datasets(root)
    if not found:
        raise AnError(f"aucun jeu AN dans {root / PREFIX}")
    loaded = rows = skipped = 0
    failures = []
    mode = "full" if full else "incremental"
    for dataset in found:
        archive = str(dataset.path.relative_to(root))
        if not full and already_loaded(conn, archive):
            skipped += 1
            continue
        row = conn.execute(
            "INSERT INTO meta.import_run (source, mode, archive) VALUES (%s, %s, %s) RETURNING id",
            (SOURCE, mode, archive),
        ).fetchone()
        assert row
        run_id = row[0]
        conn.commit()
        try:
            count = load_dataset(conn, root, dataset)
            conn.execute(
                "UPDATE meta.import_run SET status = 'succeeded', finished_at = now(),"
                " rows_loaded = %s WHERE id = %s",
                (count, run_id),
            )
            conn.commit()
        except (AnError, psycopg.Error, etree.LxmlError, zipfile.BadZipFile, ValueError) as e:
            conn.rollback()
            conn.execute(
                "UPDATE meta.import_run SET status = 'failed', finished_at = now(), error = %s"
                " WHERE id = %s",
                (str(e)[:2000], run_id),
            )
            conn.commit()
            log.error("%s : %s", archive, e)
            failures.append(archive)
            continue
        loaded += 1
        rows += count
    if failures:
        raise AnError(f"{len(failures)} jeu(x) en échec : {', '.join(failures)}")
    return Loaded(loaded, rows, skipped)


def already_loaded(conn: psycopg.Connection, archive: str) -> bool:
    return already_loaded_source(conn, SOURCE, archive)


def already_loaded_source(conn: psycopg.Connection, source: str, archive: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM meta.import_run WHERE source = %s AND archive = %s AND status = 'succeeded'",
        (source, archive),
    ).fetchone()
    return row is not None
