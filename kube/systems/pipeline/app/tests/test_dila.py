import io
import os
import tarfile
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from legidata import dila
from legidata.db import init_schema

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")
needs_db = pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent")

TEXT = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/LEGITEXT01"
ART = TEXT + "/article/LEGI/ARTI/00/00/{id}.xml"
VERSION = TEXT + "/texte/version/LEGITEXT01.xml"


def xml(id_: str, body: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<ARTICLE><ID>{id_}</ID><BLOC_TEXTUEL>{body}</BLOC_TEXTUEL></ARTICLE>\n"
    )


def write_tar(root: Path, name: str, files: dict[str, str]) -> Path:
    directory = root / "dila" / "legi"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with tarfile.open(path, "w:gz") as tar:
        for member, content in files.items():
            data = content.encode()
            info = tarfile.TarInfo(member)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    path.with_name(path.name + ".json").write_text("{}", encoding="utf-8")
    return path


def test_kind_of() -> None:
    assert dila.kind_of(ART.format(id="LEGIARTI1")) == "article"
    assert dila.kind_of(VERSION) == "version"


def test_replay_order_skips_deltas_older_than_global(tmp_path: Path) -> None:
    write_tar(tmp_path, "LEGI_20250701-210000.tar.gz", {})
    base = write_tar(tmp_path, "Freemium_legi_global_20250713-140000.tar.gz", {})
    d2 = write_tar(tmp_path, "LEGI_20250716-210000.tar.gz", {})
    d1 = write_tar(tmp_path, "LEGI_20250715-210000.tar.gz", {})
    assert dila.to_replay(tmp_path, "dila-legi") == [base, d1, d2]


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as c:
        init_schema(c)
        c.execute("DROP TABLE IF EXISTS raw_dila.document")
        c.execute("DELETE FROM meta.import_run WHERE source = 'dila-legi'")
        c.commit()
        yield c


def contents(conn: psycopg.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT id, xml FROM raw_dila.document ORDER BY id").fetchall()
    return {r[0]: r[1] for r in rows}


@needs_db
def test_global_then_deltas(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_tar(
        tmp_path,
        "Freemium_legi_global_20250713-140000.tar.gz",
        {ART.format(id="LEGIARTI1"): xml("1", "v1"), ART.format(id="LEGIARTI2"): xml("2", "é")},
    )
    write_tar(
        tmp_path,
        "LEGI_20250715-210000.tar.gz",
        {
            "20250715-210000/" + ART.format(id="LEGIARTI1"): xml("1", "v2"),
            "20250715-210000/" + ART.format(id="LEGIARTI3"): xml("3", "new"),
            "20250715-210000/liste_suppression_legi.dat": ART.format(id="LEGIARTI2")[: -len(".xml")]
            + "\n",
        },
    )
    got = dila.ingest(conn, "dila-legi", tmp_path, full=False)
    assert (got.archives, got.upserted, got.deleted) == (2, 4, 1)
    docs = contents(conn)
    assert set(docs) == {"LEGIARTI1", "LEGIARTI3"}
    assert "v2" in docs["LEGIARTI1"]
    row = conn.execute(
        "SELECT (xpath('//BLOC_TEXTUEL/text()', xml::xml))[1]::text FROM raw_dila.document"
        " WHERE id = 'LEGIARTI3'"
    ).fetchone()
    assert row == ("new",)
    # Incrémental : seul le nouveau delta est rejoué.
    write_tar(
        tmp_path,
        "LEGI_20250716-210000.tar.gz",
        {"20250716-210000/" + ART.format(id="LEGIARTI4"): xml("4", "x")},
    )
    got = dila.ingest(conn, "dila-legi", tmp_path, full=False)
    assert (got.archives, got.skipped) == (1, 2)
    assert set(contents(conn)) == {"LEGIARTI1", "LEGIARTI3", "LEGIARTI4"}
    # Full : on repart du global, même résultat.
    got = dila.ingest(conn, "dila-legi", tmp_path, full=True)
    assert got.archives == 3
    assert set(contents(conn)) == {"LEGIARTI1", "LEGIARTI3", "LEGIARTI4"}


@needs_db
def test_broken_delta_stops_and_is_retried(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_tar(
        tmp_path,
        "Freemium_legi_global_20250713-140000.tar.gz",
        {ART.format(id="LEGIARTI1"): xml("1", "v1")},
    )
    broken = tmp_path / "dila" / "legi" / "LEGI_20250715-210000.tar.gz"
    broken.write_bytes(b"pas un tar")
    with pytest.raises(dila.DilaError):
        dila.ingest(conn, "dila-legi", tmp_path, full=False)
    assert set(contents(conn)) == {"LEGIARTI1"}
    write_tar(
        tmp_path,
        "LEGI_20250715-210000.tar.gz",
        {"20250715-210000/" + ART.format(id="LEGIARTI2"): xml("2", "x")},
    )
    got = dila.ingest(conn, "dila-legi", tmp_path, full=False)
    assert (got.archives, got.skipped) == (1, 1)


def test_members_does_not_keep_tarinfo(tmp_path: Path) -> None:
    path = write_tar(
        tmp_path,
        "Freemium_legi_global_20250713-140000.tar.gz",
        {ART.format(id=f"LEGIARTI{i}"): xml(str(i), "x") for i in range(50)},
    )
    with tarfile.open(path, mode="r|gz") as tar:
        seen = 0
        for _ in dila.members_of(tar):
            seen += 1
            assert len(tar.members) <= 1
    assert seen == 50
