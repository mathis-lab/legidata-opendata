"""Chargement des dumps Sénat (Dosleg, Ameli) dans raw_senat, tels que publiés.

Les dumps sont des pg_dump en SQL brut (PostgreSQL 8.4) zippés. On ne les exécute pas :
on lit le flux, on recrée chaque table sous le nom `<base>_<table>` dans raw_senat
(types d'origine, sans séquences ni contraintes) et on y verse les blocs COPY tels quels.
Tout se fait dans une transaction : un échec laisse le chargement précédent intact.
"""

import logging
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import psycopg
from psycopg import sql

from legidata.archive import ARCHIVES, SenatDump, versions
from legidata.db import copy_in

log = logging.getLogger(__name__)

SCHEMA = "raw_senat"
CHUNK = 1 << 20
# Une instruction SQL (hors données COPY) plus longue que ça n'est pas de celles qu'on lit.
MAX_LINE = 1 << 20
# Postgres plafonne une table à 1600 colonnes : au-delà, le CREATE TABLE est mal lu.
MAX_COLUMNS = 1600
PROGRESS = 64 << 20

CREATE_TABLE = re.compile(r"^CREATE TABLE (?:(?:public|\"public\")\.)?(\"?[\w$]+\"?) \($")
COPY = re.compile(r"^COPY (?:(?:public|\"public\")\.)?(\"?[\w$]+\"?) \((.*)\) FROM stdin;$")
CLIENT_ENCODING = re.compile(r"^SET client_encoding = '([\w-]+)';$")
# Colonne d'un CREATE TABLE pg_dump : nom, type, puis DEFAULT / NOT NULL éventuels.
COLUMN = re.compile(r"^\s+(\"?[\w$]+\"?) (.+?)(?: DEFAULT .+?)?( NOT NULL)?,?$")


class DumpError(RuntimeError):
    """Dump illisible ou d'une forme inattendue."""


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    type: str
    not_null: bool


@dataclass(frozen=True, slots=True)
class Loaded:
    tables: int
    rows: int


def base_of(source: str) -> str:
    """senat-dosleg → dosleg : préfixe des tables dans raw_senat."""
    if not isinstance(ARCHIVES.get(source), SenatDump):
        raise KeyError(source)
    return source.removeprefix("senat-")


def latest_archive(root: Path, source: str) -> Path:
    """Dernière version archivée du dump (voir `legidata archive`)."""
    archive = ARCHIVES[source]
    assert isinstance(archive, SenatDump)
    found = versions(root / archive.prefix)
    if not found:
        raise DumpError(f"aucune version de {source} dans {root / archive.prefix}")
    return found[-1]


def unquote(identifier: str) -> str:
    return identifier.strip('"')


def parse_column(line: str) -> Column | None:
    """Une ligne de colonne, ou None pour une contrainte inline (CONSTRAINT …, CHECK …)."""
    stripped = line.strip()
    if stripped.startswith(("CONSTRAINT ", "CHECK ", "PRIMARY KEY", "UNIQUE ", "FOREIGN KEY")):
        return None
    match = COLUMN.match(line)
    if not match:
        raise DumpError(f"colonne illisible : {line!r}")
    return Column(unquote(match[1]), match[2], match[3] is not None)


def sql_member(archive: zipfile.ZipFile) -> zipfile.ZipInfo:
    members = [m for m in archive.infolist() if not m.is_dir()]
    if len(members) != 1 or not members[0].filename.endswith(".sql"):
        raise DumpError(
            f"un seul .sql attendu dans le zip, trouvé : {[m.filename for m in members]}"
        )
    return members[0]


class Loader:
    """Rejoue CREATE TABLE et COPY d'un dump dans raw_senat, préfixés par la base."""

    def __init__(self, conn: psycopg.Connection, base: str) -> None:
        self.conn = conn
        self.base = base
        self.encoding = "UTF8"
        self.tables: dict[str, list[Column]] = {}
        self.rows = 0

    def target(self, table: str) -> sql.Identifier:
        return sql.Identifier(SCHEMA, f"{self.base}_{table}")

    def load(self, stream: IO[bytes]) -> Loaded:
        lines = pieces(stream)
        statements = whole_lines(lines)
        for line in statements:
            if match := CLIENT_ENCODING.match(line):
                self.encoding = match[1]
            elif match := CREATE_TABLE.match(line):
                log.info("CREATE TABLE %s (mémoire %d Mo)", match[1], rss_mb())
                self.create(unquote(match[1]), take_until_close(statements))
            elif match := COPY.match(line):
                self.copy(unquote(match[1]), match[2], lines)
        if not self.tables:
            raise DumpError("aucun CREATE TABLE trouvé : forme du dump inattendue")
        self.drop_leftovers()
        return Loaded(len(self.tables), self.rows)

    def create(self, table: str, body: list[str]) -> None:
        columns = [c for c in (parse_column(line) for line in body) if c is not None]
        if not columns:
            raise DumpError(f"table sans colonne : {table}")
        self.tables[table] = columns
        definition = sql.SQL(", ").join(
            sql.SQL("{} {}{}").format(
                sql.Identifier(c.name),
                # Type recopié du dump (source officielle, colonne déjà validée par le regex).
                sql.SQL(c.type),
                sql.SQL(" NOT NULL" if c.not_null else ""),
            )
            for c in columns
        )
        target = self.target(table)
        probe = sql.Identifier(f"legidata_probe_{table}")
        with self.conn.cursor() as cur:
            # Table témoin : Postgres normalise les types, la comparaison est exacte.
            cur.execute(
                sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(probe, definition)
            )
            if columns_of(cur, sql.SQL("pg_temp.{}").format(probe)) == columns_of(cur, target):
                # Mêmes colonnes : TRUNCATE garde les vues dbt qui dépendent de la table.
                cur.execute(sql.SQL("TRUNCATE {}").format(target))
            else:
                cur.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(target))
                cur.execute(sql.SQL("CREATE TABLE {} ({})").format(target, definition))
            cur.execute(sql.SQL("DROP TABLE pg_temp.{}").format(probe))

    def copy(self, table: str, columns: str, lines: Iterator[tuple[bytes, bool]]) -> None:
        if table not in self.tables:
            raise DumpError(f"COPY avant CREATE TABLE : {table}")
        names = sql.SQL(", ").join(sql.Identifier(unquote(c.strip())) for c in columns.split(","))
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(self.target(table), names)
        with self.conn.cursor() as cur:
            # Les octets passent tels quels : Postgres les convertit depuis l'encodage du dump.
            cur.execute(
                sql.SQL("SET LOCAL client_encoding = {}").format(sql.Literal(self.encoding))
            )
            log.info("%s.%s_%s : COPY…", SCHEMA, self.base, table)
            sent = 0
            with copy_in(cur, statement) as copy:
                # COPY accepte les données par morceaux quelconques : une ligne géante passe
                # en plusieurs écritures, la fin du bloc est une ligne `\.` entière.
                for raw, starts_line in lines:
                    if starts_line and raw.rstrip(b"\r\n") == b"\\.":
                        break
                    copy.write(raw)
                    sent += len(raw)
                    if sent // PROGRESS != (sent - len(raw)) // PROGRESS:
                        log.info("  %d Mo envoyés, mémoire %d Mo", sent >> 20, rss_mb())
                else:
                    raise DumpError(f"COPY {table} non terminé (dump tronqué ?)")
            count = cur.rowcount
            self.rows += count
            cur.execute("SET LOCAL client_encoding = 'UTF8'")
        log.info("%s.%s_%s : %d lignes", SCHEMA, self.base, table, count)

    def drop_leftovers(self) -> None:
        """Tables d'un dump précédent absentes de celui-ci."""
        rows = self.conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = %s AND tablename LIKE %s",
            (SCHEMA, f"{self.base}\\_%"),
        ).fetchall()
        known = {f"{self.base}_{t}" for t in self.tables}
        for (name,) in rows:
            if name not in known:
                self.conn.execute(
                    sql.SQL("DROP TABLE {} CASCADE").format(sql.Identifier(SCHEMA, name))
                )


def rss_mb() -> int:
    """Mémoire résidente du processus (Linux), pour suivre un gros chargement."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * 4096 >> 20
    except OSError:
        return -1


def columns_of(
    cur: psycopg.Cursor[tuple[object, ...]], table: sql.Composable
) -> list[tuple[object, ...]]:
    """(nom, type, not null) des colonnes d'une table ; vide si elle n'existe pas."""
    regclass = sql.SQL("to_regclass({})").format(sql.Literal(table.as_string(cur)))
    query = sql.SQL(
        "SELECT attname, format_type(atttypid, atttypmod), attnotnull FROM pg_attribute"
        " WHERE attrelid = {} AND attnum > 0 AND NOT attisdropped ORDER BY attnum"
    ).format(regclass)
    return cur.execute(query).fetchall()


def pieces(stream: IO[bytes]) -> Iterator[tuple[bytes, bool]]:
    """Lignes du flux, coupées à CHUNK octets : (morceau, commence une ligne).

    Une ligne n'est jamais gardée entière en mémoire : un champ texte géant (amendement)
    ou un fichier sans fin de ligne ne fait pas exploser le pod.
    """
    starts_line = True
    while chunk := stream.readline(CHUNK):
        yield chunk, starts_line
        starts_line = chunk.endswith(b"\n")


def whole_lines(lines: Iterator[tuple[bytes, bool]]) -> Iterator[str]:
    """Lignes entières hors données COPY ; une ligne de plus de MAX_LINE octets est sautée.

    Ne lit jamais au-delà de la ligne rendue : COPY reprend le flux brut juste après.
    """
    buf = b""
    for raw, starts_line in lines:
        if starts_line:
            buf = b""
        if len(buf) <= MAX_LINE:
            buf += raw
        if raw.endswith(b"\n") and len(buf) <= MAX_LINE:
            yield buf.decode("ascii", errors="replace").rstrip("\r\n")


def take_until_close(lines: Iterator[str]) -> list[str]:
    """Colonnes d'un CREATE TABLE, jusqu'à sa parenthèse fermante.

    La fin peut porter des options sur la même ligne ou les suivantes (`)` puis
    `WITH OIDS;` en 8.4) : on les saute jusqu'au `;`.
    """
    body: list[str] = []
    for line in lines:
        if line.startswith(")"):
            if not line.rstrip().endswith(";"):
                for rest in lines:
                    if rest.rstrip().endswith(";"):
                        break
            return body
        body.append(line)
        if len(body) > MAX_COLUMNS:
            raise DumpError(f"CREATE TABLE sans fin après {MAX_COLUMNS} lignes : {body[0]!r}")
    raise DumpError("CREATE TABLE non terminé")


def load_dump(conn: psycopg.Connection, source: str, path: Path) -> Loaded:
    """Charge le dump zippé `path` (une transaction ; à l'appelant de valider)."""
    base = base_of(source)
    with zipfile.ZipFile(path) as archive, archive.open(sql_member(archive)) as stream:
        return Loader(conn, base).load(stream)


def ingest(conn: psycopg.Connection, source: str, root: Path, full: bool) -> Loaded | None:
    """Charge la dernière version archivée, journalisée dans meta.import_run.

    En incrémental, une version déjà chargée avec succès n'est pas rechargée (None).
    """
    path = latest_archive(root, source)
    archive = str(path.relative_to(root))
    mode = "full" if full else "incremental"
    if not full and already_loaded(conn, source, archive):
        log.info("%s : %s déjà chargé", source, archive)
        return None
    row = conn.execute(
        "INSERT INTO meta.import_run (source, mode, archive) VALUES (%s, %s, %s) RETURNING id",
        (source, mode, archive),
    ).fetchone()
    assert row
    run_id = row[0]
    conn.commit()
    try:
        loaded = load_dump(conn, source, path)
        conn.execute(
            "UPDATE meta.import_run SET status = 'succeeded', finished_at = now(), rows_loaded = %s"
            " WHERE id = %s",
            (loaded.rows, run_id),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.execute(
            "UPDATE meta.import_run SET status = 'failed', finished_at = now(), error = %s"
            " WHERE id = %s",
            (str(e)[:2000], run_id),
        )
        conn.commit()
        raise
    return loaded


def already_loaded(conn: psycopg.Connection, source: str, archive: str) -> bool:
    row = conn.execute(
        "SELECT archive FROM meta.import_run WHERE source = %s AND status = 'succeeded'"
        " ORDER BY started_at DESC LIMIT 1",
        (source,),
    ).fetchone()
    return row is not None and row[0] == archive
