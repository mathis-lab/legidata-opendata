import io
import os
import zipfile
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from legidata import an
from legidata.db import init_schema

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")
needs_db = pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent")

NS = 'xmlns="http://schemas.assemblee-nationale.fr/referentiel"'
# 14e législature : un seul gros fichier ; les mandats (avec uid) restent dans leur acteur.
EXPORT = f"""<?xml version="1.0" encoding="UTF-8"?>
<export {NS}>
  <organes><organe><uid>PO1</uid><libelle>Assemblée</libelle></organe></organes>
  <acteurs>
    <acteur><uid>PA1</uid><nom>Égalité</nom>
      <mandats><mandat><uid>PM1</uid></mandat><mandat><uid>PM2</uid></mandat></mandats>
    </acteur>
    <acteur><uid>PA2</uid><nom>B</nom></acteur>
  </acteurs>
</export>
"""
# 15e et suivantes : un fichier par objet.
SCRUTIN = f'<?xml version="1.0" encoding="UTF-8"?><scrutin {NS}><uid>VTANR5L15V1</uid></scrutin>'


def zip_bytes(members: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in members.items():
            z.writestr(name, content)
    return buf.getvalue()


def write_version(root: Path, leg: int, stem: str, name: str, members: dict[str, str]) -> Path:
    directory = root / "an" / str(leg) / stem / "xml"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(zip_bytes(members))
    path.with_name(path.name + ".json").write_text("{}", encoding="utf-8")
    return path


def test_split_single_file_keeps_nested_objects_inside() -> None:
    objs = list(an.split_xml(io.BytesIO(EXPORT.encode())))
    assert [(o.tag, o.uid) for o in objs] == [
        ("organe", "PO1"),
        ("acteur", "PA1"),
        ("acteur", "PA2"),
    ]
    assert objs[1].xml is not None
    assert b"PM2" in objs[1].xml
    assert "Égalité" in objs[1].xml.decode()


def test_split_one_object_per_file() -> None:
    objs = list(an.split_xml(io.BytesIO(SCRUTIN.encode())))
    assert [(o.tag, o.uid) for o in objs] == [("scrutin", "VTANR5L15V1")]


def test_datasets_take_latest_version(tmp_path: Path) -> None:
    write_version(
        tmp_path, 14, "amo/tous_acteurs/AMO", "20261025T050000Z.xml.zip", {"a.xml": EXPORT}
    )
    latest = write_version(
        tmp_path, 14, "amo/tous_acteurs/AMO", "20261026T050000Z.xml.zip", {"a.xml": EXPORT}
    )
    found = an.datasets(tmp_path)
    assert [(d.legislature, d.stem, d.path) for d in found] == [
        (14, "amo/tous_acteurs/AMO", latest)
    ]


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as c:
        init_schema(c)
        c.execute("DROP TABLE IF EXISTS raw_an.document")
        c.execute("DELETE FROM meta.import_run WHERE source = 'an'")
        c.commit()
        yield c


@needs_db
def test_ingest_loads_replaces_and_skips(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(tmp_path, 14, "amo/AMO", "20261025T050000Z.xml.zip", {"x/AMO.xml": EXPORT})
    write_version(
        tmp_path, 15, "loi/scrutins/Scrutins", "20261025T050000Z.xml.zip", {"xml/V1.xml": SCRUTIN}
    )
    got = an.ingest(conn, tmp_path, full=False)
    assert (got.datasets, got.rows, got.skipped) == (2, 4, 0)
    row = conn.execute(
        "SELECT (xpath('//r:nom/text()', xml, ARRAY[ARRAY['r', %s]]))[1]::text"
        " FROM raw_an.document WHERE uid = 'PA1'",
        ("http://schemas.assemblee-nationale.fr/referentiel",),
    ).fetchone()
    assert row == ("Égalité",)
    assert an.ingest(conn, tmp_path, full=False).skipped == 2
    # Nouvelle version : les lignes du jeu sont remplacées, pas ajoutées.
    write_version(
        tmp_path, 15, "loi/scrutins/Scrutins", "20261026T050000Z.xml.zip", {"V1.xml": SCRUTIN}
    )
    got = an.ingest(conn, tmp_path, full=False)
    assert (got.datasets, got.skipped) == (1, 1)
    assert conn.execute("SELECT count(*) FROM raw_an.document").fetchone() == (4,)


@needs_db
def test_broken_dataset_keeps_previous_load(conn: psycopg.Connection, tmp_path: Path) -> None:
    write_version(
        tmp_path, 15, "loi/scrutins/Scrutins", "20261025T050000Z.xml.zip", {"V1.xml": SCRUTIN}
    )
    an.ingest(conn, tmp_path, full=False)
    write_version(
        tmp_path,
        15,
        "loi/scrutins/Scrutins",
        "20261026T050000Z.xml.zip",
        {"V1.xml": "<scrutin><uid>"},
    )
    with pytest.raises(an.AnError):
        an.ingest(conn, tmp_path, full=False)
    assert conn.execute("SELECT count(*) FROM raw_an.document").fetchone() == (1,)
