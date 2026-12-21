import os
import zipfile
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from legidata.db import init_schema
from legidata.senat import DumpError, ingest, parse_column

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")
needs_db = pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent")

# Forme d'un pg_dump 8.4 en SQL brut, comme ceux de data.senat.fr (Ameli est en LATIN1).
DUMP = """--
-- PostgreSQL database dump
--

SET statement_timeout = 0;
SET client_encoding = 'LATIN1';
SET standard_conforming_strings = off;
SET search_path = public, pg_catalog;

ALTER TABLE ONLY public.amd DROP CONSTRAINT amd_pkey;
DROP TABLE public.amd;

CREATE SEQUENCE amd_id_seq
    START WITH 1
    INCREMENT BY 1;

CREATE TABLE amd (
    id integer DEFAULT nextval('amd_id_seq'::regclass) NOT NULL,
    num character varying(8),
    obj text,
    datdep date,
    mnt numeric(10,2),
    CONSTRAINT amd_num_check CHECK (((num)::text <> ''::text))
);

COPY amd (id, num, obj, datdep, mnt) FROM stdin;
1	1 rect.	R\xe9daction globale\\tavec tabulation	2009-10-01	12.50
2	2	\\N	\\N	\\N
\\.

ALTER TABLE ONLY amd
    ADD CONSTRAINT amd_pkey PRIMARY KEY (id);

CREATE INDEX amd_num_idx ON amd USING btree (num);
"""


def write_version(root: Path, name: str, dump: str | bytes) -> Path:
    directory = root / "senat" / "ameli"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    data = dump.encode("latin-1") if isinstance(dump, str) else dump
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ameli.sql", data)
    path.with_name(path.name + ".json").write_text("{}", encoding="utf-8")
    return path


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as c:
        init_schema(c)
        c.execute("DROP VIEW IF EXISTS raw_senat.test_amd_view")
        c.execute("DROP TABLE IF EXISTS raw_senat.ameli_amd, raw_senat.ameli_old CASCADE")
        c.execute("DELETE FROM meta.import_run WHERE source = 'senat-ameli'")
        c.commit()
        yield c


def test_parse_column() -> None:
    column = parse_column("    id integer DEFAULT nextval('a_seq'::regclass) NOT NULL,")
    assert column is not None
    assert (column.name, column.type, column.not_null) == ("id", "integer", True)
    column = parse_column("    mnt numeric(10,2)")
    assert column is not None
    assert column.type == "numeric(10,2)"
    assert parse_column("    CONSTRAINT c CHECK ((x > 0))") is None


@needs_db
def test_loads_dump_as_published(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    loaded = ingest(conn, "senat-ameli", tmp_path, full=False)
    assert loaded is not None
    assert (loaded.tables, loaded.rows) == (1, 2)
    rows = conn.execute("SELECT id, num, obj, datdep, mnt FROM raw_senat.ameli_amd ORDER BY id")
    first, second = rows.fetchall()
    assert first[2] == "Rédaction globale\tavec tabulation"
    assert str(first[4]) == "12.50"
    assert second[2:] == (None, None, None)
    run = conn.execute(
        "SELECT status, rows_loaded, archive FROM meta.import_run WHERE source = 'senat-ameli'"
    ).fetchone()
    assert run == ("succeeded", 2, "senat/ameli/20261025T030000Z.zip")


@needs_db
def test_same_version_is_skipped_unless_full(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    assert ingest(conn, "senat-ameli", tmp_path, full=False) is not None
    assert ingest(conn, "senat-ameli", tmp_path, full=False) is None
    assert ingest(conn, "senat-ameli", tmp_path, full=True) is not None
    row = conn.execute("SELECT count(*) FROM raw_senat.ameli_amd").fetchone()
    assert row == (2,)


@needs_db
def test_reload_keeps_dependent_views(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    ingest(conn, "senat-ameli", tmp_path, full=False)
    conn.execute("CREATE VIEW raw_senat.test_amd_view AS SELECT id FROM raw_senat.ameli_amd")
    conn.execute("CREATE TABLE raw_senat.ameli_old (x int)")
    conn.commit()
    write_version(tmp_path, "20261026T030000Z.zip", DUMP)
    ingest(conn, "senat-ameli", tmp_path, full=False)
    row = conn.execute("SELECT count(*) FROM raw_senat.test_amd_view").fetchone()
    assert row == (2,)
    # Une table absente du nouveau dump disparaît.
    assert conn.execute("SELECT to_regclass('raw_senat.ameli_old')").fetchone() == (None,)


@needs_db
def test_changed_columns_recreate_table(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    ingest(conn, "senat-ameli", tmp_path, full=False)
    changed = DUMP.replace("    mnt numeric(10,2),", "    mnt numeric(10,2),\n    extra text,")
    changed = changed.replace("datdep, mnt) FROM", "datdep, mnt, extra) FROM")
    changed = changed.replace("12.50\n", "12.50\tx\n").replace(
        "\\N\t\\N\t\\N\n", "\\N\t\\N\t\\N\t\\N\n"
    )
    write_version(tmp_path, "20261026T030000Z.zip", changed)
    ingest(conn, "senat-ameli", tmp_path, full=False)
    row = conn.execute("SELECT extra FROM raw_senat.ameli_amd WHERE id = 1").fetchone()
    assert row == ("x",)


@needs_db
def test_truncated_dump_keeps_previous_load(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    ingest(conn, "senat-ameli", tmp_path, full=False)
    write_version(tmp_path, "20261026T030000Z.zip", DUMP[: DUMP.index("\\.")])
    with pytest.raises(DumpError):
        ingest(conn, "senat-ameli", tmp_path, full=False)
    row = conn.execute("SELECT count(*) FROM raw_senat.ameli_amd").fetchone()
    assert row == (2,)
    runs = conn.execute(
        "SELECT status FROM meta.import_run WHERE source = 'senat-ameli' ORDER BY id"
    ).fetchall()
    assert runs == [("succeeded",), ("failed",)]


@needs_db
def test_lines_longer_than_chunk_are_streamed(
    conn: psycopg.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("legidata.senat.CHUNK", 8)
    write_version(tmp_path, "20261025T030000Z.zip", DUMP)
    loaded = ingest(conn, "senat-ameli", tmp_path, full=False)
    assert loaded is not None
    row = conn.execute("SELECT obj FROM raw_senat.ameli_amd WHERE id = 1").fetchone()
    assert row == ("Rédaction globale\tavec tabulation",)


@needs_db
def test_table_options_after_closing_parenthesis(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(
        tmp_path, "20261025T030000Z.zip", DUMP.replace("\n);\n\nCOPY", "\n)\nWITH OIDS;\n\nCOPY")
    )
    loaded = ingest(conn, "senat-ameli", tmp_path, full=False)
    assert loaded is not None
    assert loaded.rows == 2
