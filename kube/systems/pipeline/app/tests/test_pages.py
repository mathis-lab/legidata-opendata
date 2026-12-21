import gzip
import json
import os
from pathlib import Path

import psycopg
import pytest

from legidata.db import init_schema
from legidata.pages import DDL, Bloc, PageError, blocs, load, pages

# AN d'avant 2017 : windows-1252, titre d'article en gras centré, menus et pied de page.
AN_L14 = """<html><head><meta http-equiv="Content-Type" content="text/html; charset=windows-1252">
<title>Projet de loi</title><script>var x = "Article 9";</script></head><body>
<nav><ul><li>Accueil</li></ul></nav>
<p style="text-align: center"><b><a name="P34_847"></a>Article 1<sup>er</sup></b></p>
<p style="text-align: center"><i>(Non modifié)</i></p>
<p style="text-align: justify"><span>Le code est ainsi<br>modifié :</span></p>
<p style="text-align: justify">1° L’article L. 1 est abrogé&nbsp;;</p>
<hr size="1" noshade><footer>© Assemblée nationale</footer></body></html>
""".encode("cp1252")

# Sénat récent : pastille d'alinéa en attribut, texte dans un bloc imbriqué, tableau.
SENAT = """<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>
<div class="article">Article 2
<p data-pastille="1" id="AMELI_SUB_4_1_PASTILLE_1__Article_2"><span>I. – Texte</span></p>
<p data-pastille="2"><span>II. – Suite</span></p>
après</div><table><tr><td>Ligne</td><td>10</td></tr></table></body></html>
""".encode()


def texts(got: list[Bloc]) -> list[str]:
    return [b.texte for b in got]


def test_an_l14_blocks() -> None:
    got = blocs(AN_L14)
    assert texts(got) == [
        "Article 1er",
        "(Non modifié)",
        "Le code est ainsi modifié :",
        "1° L’article L. 1 est abrogé ;",
    ]
    assert [b.ordre for b in got] == [1, 2, 3, 4]
    assert got[0].balise == "p"


def test_senat_blocks_keep_attributes_and_loose_text() -> None:
    got = blocs(SENAT)
    assert texts(got) == ["Article 2", "I. – Texte", "II. – Suite", "après", "Ligne", "10"]
    assert (got[0].balise, got[0].classe) == ("div", "article")
    assert (got[1].pastille, got[1].ident) == ("1", "AMELI_SUB_4_1_PASTILLE_1__Article_2")
    assert got[2].pastille == "2" and got[2].ident is None
    assert got[4].balise == "td"


def test_empty_and_unknown_charset() -> None:
    assert blocs(b"") == []
    assert texts(blocs(b'<meta charset="x-inconnu"><p>\xc3\xa9t\xc3\xa9</p>')) == ["été"]


def test_deep_nesting() -> None:
    deep = b"<div>" * 1000 + b"<p>fond</p>" + b"</div>" * 1000
    assert texts(blocs(deep)) == ["fond"]


def store(root: Path, assemblee: str, cle: str, content: bytes, url: str | None) -> None:
    path = root / "textes" / assemblee / f"{cle}.html.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(content))
    meta = {"url": url} if url else {}
    path.with_name(path.name + ".json").write_text(json.dumps(meta), encoding="utf-8")


def test_pages_lists_archived_texts(tmp_path: Path) -> None:
    store(tmp_path, "senat", "pjl20-551", SENAT, "https://www.senat.fr/leg/pjl20-551.html")
    store(tmp_path, "an", "PIONANR5L14B0123", AN_L14, "https://www.assemblee-nationale.fr/x")
    (tmp_path / "textes/absents.json").write_text("{}", encoding="utf-8")
    assert [(p.cle, p.url) for p in pages(tmp_path, "senat")] == [
        ("pjl20-551", "https://www.senat.fr/leg/pjl20-551.html")
    ]
    store(tmp_path, "senat", "pjl20-552", SENAT, None)
    with pytest.raises(PageError, match="sans url"):
        pages(tmp_path, "senat")


DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_load_replaces_an_assembly(tmp_path: Path) -> None:
    store(tmp_path, "senat", "pjl20-551", SENAT, "https://www.senat.fr/leg/pjl20-551.html")
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        conn.execute(DDL)
        try:
            assert load(conn, tmp_path, "senat") == (1, 6)
            assert load(conn, tmp_path, "senat") == (1, 6)  # rejouable
            rows = conn.execute(
                "SELECT ordre, pastille, texte FROM raw_textes.bloc"
                " WHERE assemblee = 'senat' AND cle = 'pjl20-551' ORDER BY ordre LIMIT 2"
            ).fetchall()
            assert rows == [(1, None, "Article 2"), (2, "1", "I. – Texte")]
            page = conn.execute(
                "SELECT url, archive, blocs FROM raw_textes.page WHERE cle = 'pjl20-551'"
            ).fetchone()
            assert page == (
                "https://www.senat.fr/leg/pjl20-551.html",
                "textes/senat/pjl20-551.html.gz",
                6,
            )
            with pytest.raises(PageError, match="aucun texte"):
                load(conn, tmp_path, "an")
        finally:
            conn.rollback()  # la base locale garde son jeu de la CI
