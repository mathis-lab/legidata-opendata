import gzip
import io
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from legidata import archive, textes
from legidata.archive import ArchiveError, read_sidecar
from legidata.textes import Texte, an_texte, archive_textes, copy_rows, inventaire, senat_texte

NS = 'xmlns="http://schemas.assemblee-nationale.fr/referentiel"'
# 14e législature : un seul fichier, ancien schéma (identifiant/saisine).
AMENDEMENTS_14 = f"""<?xml version="1.0" encoding="UTF-8"?>
<amendements {NS}>
  <amendement><uid>AMANR5L14A1</uid>
    <identifiant><saisine><refTexteLegislatif>PRJLANR5L14BTC0628</refTexteLegislatif></saisine>
    </identifiant></amendement>
  <amendement><uid>AMANR5L14A2</uid>
    <identifiant><saisine><refTexteLegislatif>PIONANR5L14B0123</refTexteLegislatif></saisine>
    </identifiant></amendement>
</amendements>
"""
# 17e : un fichier par amendement.
AMENDEMENT_17 = (
    f'<?xml version="1.0" encoding="UTF-8"?><amendement {NS}><uid>AMANR5L17A9</uid>'
    "<texteLegislatifRef>PRJLANR5L17B0324</texteLegislatifRef></amendement>"
)

# Ameli : pg_dump LATIN1, `amd` avant `txt_ameli` (ordre alphabétique), champ géant inclus.
AMELI = (
    "SET client_encoding = 'LATIN1';\n"
    "COPY amd (id, txtid, dis) FROM stdin;\n"
    "1\t10\tR\xe9diger ainsi\n"
    f"2\t11\t{'x' * 200_000}\n"
    "3\t10\t\\N\n"
    "4\t\\N\tsans texte\n"
    "\\.\n"
    "COPY ses (id, typid, ann, lil) FROM stdin;\n"
    "5\t1\t2020\t2020-2021\n"
    "6\t1\t2001\t2001-2002\n"
    "\\.\n"
    "COPY txt_ameli (id, num, natid, sesdepid, txttyp) FROM stdin;\n"
    "10\t551\t1\t5\tS\n"
    "11\t326 rectifi\xe9\t2\t6\tC\n"
    "12\t9\t1\t5\tS\n"
    "\\.\n"
)

# Dossiers législatifs AN : documents imbriqués, seuls les textes de loi comptent.
DOSSIERS_17 = f"""<?xml version="1.0" encoding="UTF-8"?>
<export {NS} xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><textesLegislatifs>
  <document xsi:type="texteLoi_Type"><uid>PIONANR5L17B0856</uid>
    <denominationStructurelle>Proposition de loi</denominationStructurelle></document>
  <document xsi:type="texteLoi_Type"><uid>PIONANR5L17BTA0120</uid>
    <denominationStructurelle>Proposition de loi</denominationStructurelle></document>
  <document xsi:type="texteLoi_Type"><uid>PRJLANR5L17B0324</uid>
    <denominationStructurelle>Projet de loi</denominationStructurelle></document>
  <document xsi:type="texteLoi_Type"><uid>PIONSNR5S459B0655</uid>
    <denominationStructurelle>Proposition de loi</denominationStructurelle></document>
  <document xsi:type="texteLoi_Type"><uid>PIRNANR5L17B0900</uid>
    <denominationStructurelle>Proposition de résolution</denominationStructurelle></document>
  <document xsi:type="rapportParlementaire_Type"><uid>RAPPANR5L17B1437</uid>
    <denominationStructurelle>Rapport</denominationStructurelle></document>
</textesLegislatifs></export>
"""

# Dosleg : texurl vers www.senat.fr/leg/, l'AN, un rapport ; vide.
DOSLEG = (
    "SET client_encoding = 'LATIN1';\n"
    "COPY texte (texcod, sesann, texnum, texurl) FROM stdin;\n"
    "1\t2020\t551\tpjl20-551.html\n"
    "2\t2024\t108\tppl24-108.html   \n"
    "3\t2024\t41\ttas24-041.html\n"
    "4\t2015\t3\thttp://www.assemblee-nationale.fr/14/projets/pl3147.asp\n"
    "5\t2024\t9\tppr24-009.html\n"
    "6\t1998\t153\tpjl153.html\n"
    "7\t2024\t10\t\\N\n"
    "\\.\n"
)

T1 = datetime(2026, 10, 25, 23, 0, tzinfo=UTC)


def write_zip(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, content in members.items():
            z.writestr(name, content)
    path.with_name(path.name + ".json").write_text("{}", encoding="utf-8")


def archive_root(root: Path) -> Path:
    write_zip(
        root / "an/14/loi/amendements_legis/Amendements_XIV/xml/20261020T030000Z.xml.zip",
        {"Amendements_XIV.xml": AMENDEMENTS_14.encode()},
    )
    write_zip(
        root / "an/17/loi/amendements_div_legis/Amendements/xml/20261025T030000Z.xml.zip",
        {"json/AMANR5L17A9.xml": AMENDEMENT_17.encode()},
    )
    # Les dossiers donnent les versions des textes de loi ; un autre jeu n'est pas lu.
    write_zip(
        root / "an/17/loi/dossiers_legislatifs/Dossiers_Legislatifs/xml/20261025T030000Z.xml.zip",
        {"Dossiers_Legislatifs.xml": DOSSIERS_17.encode()},
    )
    write_zip(
        root / "an/17/vp/questions/Questions/xml/20261025T030000Z.xml.zip",
        {"q.xml": b"<pas-du-xml"},
    )
    write_zip(root / "senat/ameli/20261025T020000Z.zip", {"ameli.sql": AMELI.encode("latin-1")})
    write_zip(root / "senat/dosleg/20261025T020000Z.zip", {"dosleg.sql": DOSLEG.encode("latin-1")})
    return root


def test_an_urls() -> None:
    assert an_texte("PRJLANR5L17B0324") == Texte(
        "an",
        "PRJLANR5L17B0324",
        "https://www.assemblee-nationale.fr/dyn/opendata/PRJLANR5L17B0324.html",
    )
    assert an_texte("PIONANR5L15BTC1234")
    assert an_texte("PRJLANR5L14BTC0628").url.endswith("/14/ta-commission/r0628-a0.asp")
    assert an_texte("PIONANR5L14B0123").url.endswith("/14/propositions/pion0123.asp")
    assert an_texte("PRJLANR5L14B2302").url.endswith("/14/projets/pl2302.asp")
    assert an_texte("RAPPANR5L14B0001") is None
    assert an_texte("PRJLANR5L13B0001") is None
    assert an_texte("n'importe quoi") is None


def test_senat_urls() -> None:
    assert senat_texte(1, "551", 2020) == Texte(
        "senat", "pjl20-551", "https://www.senat.fr/leg/pjl20-551.html"
    )
    assert senat_texte(2, "30", 2017).url.endswith("/leg/ppl17-030.html")
    assert senat_texte(3, "387 rect.", 2005).cle == "ppr05-387"
    assert senat_texte(1, "9", 1999).cle == "pjl99-009"
    assert senat_texte(6, "1", 2002) is None
    assert senat_texte(1, "rect.", 2002) is None


def test_copy_rows_reads_ids_and_skips_giant_fields() -> None:
    rows = list(copy_rows(io.BytesIO(AMELI.encode("latin-1")), {"amd": ("id", "txtid")}))
    assert rows == [
        ("amd", {"id": "1", "txtid": "10"}),
        ("amd", {"id": "2", "txtid": "11"}),
        ("amd", {"id": "3", "txtid": "10"}),
        ("amd", {"id": "4", "txtid": None}),
    ]


def test_copy_rows_decodes_dump_encoding() -> None:
    rows = list(copy_rows(io.BytesIO(AMELI.encode("latin-1")), {"txt_ameli": ("num",)}))
    assert ("txt_ameli", {"num": "326 rectifié"}) in rows


def test_copy_rows_errors() -> None:
    with pytest.raises(ArchiveError, match="sans colonne"):
        list(copy_rows(io.BytesIO(AMELI.encode("latin-1")), {"ses": ("absente",)}))
    truncated = AMELI.split("\\.\n")[0]
    with pytest.raises(ArchiveError, match="non terminé"):
        list(copy_rows(io.BytesIO(truncated.encode("latin-1")), {"amd": ("id",)}))


def test_inventaire_lists_amended_texts_then_law_versions(tmp_path: Path) -> None:
    keys = [(t.assemblee, t.cle) for t in inventaire(archive_root(tmp_path))]
    # Textes amendés d'abord, puis les autres versions, adoptées avant déposées : ni doublon
    # (PRJLANR5L17B0324, pjl20-551), ni résolution, rapport, texte du Sénat listé par l'AN
    # (le Sénat le donne sous son signet), ni page hors /leg/.
    assert keys == [
        ("an", "PIONANR5L14B0123"),
        ("an", "PRJLANR5L14BTC0628"),
        ("an", "PRJLANR5L17B0324"),
        ("senat", "pjl20-551"),
        ("senat", "ppl01-326"),
        ("an", "PIONANR5L17BTA0120"),
        ("senat", "tas24-041"),
        ("an", "PIONANR5L17B0856"),
        ("senat", "ppl24-108"),
    ]
    tas = inventaire(tmp_path)[6]
    assert tas.url == "https://www.senat.fr/leg/tas24-041.html"


def test_inventaire_without_ameli_or_dosleg_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ArchiveError, match="Ameli"):
        inventaire(tmp_path)
    archive_root(tmp_path)
    for f in (tmp_path / "senat" / "dosleg").iterdir():
        f.unlink()
    with pytest.raises(ArchiveError, match="Dosleg"):
        inventaire(tmp_path)


class Site:
    """Sites AN et Sénat en mémoire ; note chaque GET."""

    def __init__(self, pages: dict[str, bytes], fail: set[str] | None = None) -> None:
        self.pages = pages
        self.fail = fail or set()
        self.gets: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.gets.append(url)
        if url in self.fail:
            return httpx.Response(503)
        if url not in self.pages:
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, content=self.pages[url])

    def client(self) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(self),
            event_hooks={"request": [archive._check_request]},
        )


A = Texte(
    "an",
    "PRJLANR5L17B0324",
    "https://www.assemblee-nationale.fr/dyn/opendata/PRJLANR5L17B0324.html",
)
B = Texte("senat", "pjl20-551", "https://www.senat.fr/leg/pjl20-551.html")
C = Texte("senat", "pjl20-552", "https://www.senat.fr/leg/pjl20-552.html")


class Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


def run(root: Path, site: Site, liste: list[Texte], budget: float = 3600, when: datetime = T1):
    clock = Clock()
    with site.client() as client:
        got = archive_textes(
            root,
            client,
            liste,
            budget=budget,
            now=lambda: when,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
        )
    return got, clock


def test_archive_once_compressed_with_pause(tmp_path: Path) -> None:
    site = Site({A.url: "<p>Article 1er é</p>".encode(), B.url: b"<p>B</p>"})
    got, clock = run(tmp_path, site, [A, B, C])
    assert (got.nouveaux, got.absents, got.echecs) == (2, 1, 0)
    assert clock.sleeps == [textes.PAUSE, textes.PAUSE]  # pas de pause avant la 1re requête
    stored = tmp_path / "textes/an/PRJLANR5L17B0324.html.gz"
    assert gzip.decompress(stored.read_bytes()).decode() == "<p>Article 1er é</p>"
    assert read_sidecar(stored)["url"] == A.url
    assert C.url in textes.read_absents(tmp_path)

    got, _ = run(tmp_path, site, [A, B, C])
    assert (got.nouveaux, got.presents, got.absents) == (0, 2, 1)
    assert len(site.gets) == 3  # rien de retéléchargé, le 404 pas redemandé


def test_absent_retried_after_delay(tmp_path: Path) -> None:
    site = Site({})
    run(tmp_path, site, [C])
    site.pages[C.url] = b"<p>C</p>"
    got, _ = run(tmp_path, site, [C], when=T1 + textes.RETRY_ABSENT + timedelta(days=1))
    assert got.nouveaux == 1
    assert C.url not in textes.read_absents(tmp_path)


def test_failure_is_retried_next_time_and_budget_stops(tmp_path: Path) -> None:
    site = Site({A.url: b"a", B.url: b"b", C.url: b"c"}, fail={A.url})
    got, _ = run(tmp_path, site, [A, B, C], budget=textes.PAUSE)
    # A échoue, B passe après une pause qui épuise le budget, C attend le passage suivant.
    assert (got.echecs, got.nouveaux, got.restants) == (1, 1, 1)
    assert not (tmp_path / A.path).exists()
    assert not list(tmp_path.rglob("*.part"))
    site.fail.clear()
    got, _ = run(tmp_path, site, [A, B, C])
    assert (got.nouveaux, got.presents) == (2, 1)


def test_unofficial_url_is_refused(tmp_path: Path) -> None:
    evil = Texte("an", "X", "https://example.org/x.html")
    got, _ = run(tmp_path, Site({}), [evil])
    assert got.echecs == 1
