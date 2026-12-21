import fcntl
import gzip
import os
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import psycopg
import pytest

from legidata import archive, unitaires
from legidata.db import init_schema
from legidata.unitaires import Horloge, amendement_path, amendements_cites, archive_unitaires

NS = 'xmlns="http://schemas.assemblee-nationale.fr/referentiel"'
SITE = "https://www.assemblee-nationale.fr/dyn/opendata"
A15 = "AMANR5L15PO59051B0498P0D1N000002"
A16 = "AMANR5L16PO791932BTC0917P0D1N000516"
A17 = "AMANR5L17PO838901B2141P0D1N000915"
LISTE_1 = (
    f"2020-09-30 08:00:00;{SITE}/{A15}.xml\n"
    f"2020-09-30 08:00:00;{SITE}/{A15}.pdf\n"
    f"2020-09-30 09:00:00;{SITE}/CRSANR5L15S2020O1N001.xml\n"
).encode()
LISTE_2 = (
    f"2020-10-01 10:00:00;{SITE}/{A16}.xml\n"
    f"2020-10-01 10:05:00;{SITE}/{A17}.xml\n"
    f"2020-10-01 10:06:00;{SITE}/{A15}.xml\n"  # republié : téléchargé une fois
).encode()


def amdt(uid: str) -> bytes:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<amendement {NS}><uid>{uid}</uid>'
        "<texteLegislatifRef>PRJLANR5L15B0498</texteLegislatifRef></amendement>"
    ).encode()


class Site:
    def __init__(self, pages: dict[str, bytes], fail: dict[str, int] | None = None) -> None:
        self.pages = pages
        self.fail = fail or {}  # url → nombre de 503 avant de répondre
        self.gets: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.gets.append(url)
        if self.fail.get(url, 0) > 0:
            self.fail[url] -= 1
            return httpx.Response(503)
        if url not in self.pages:
            return httpx.Response(404)
        return httpx.Response(200, content=self.pages[url])

    def client(self) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(self),
            event_hooks={"request": [archive._check_request]},
        )


class Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


NOW = datetime(2026, 10, 27, tzinfo=UTC)


@pytest.fixture(autouse=True)
def deux_jours(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(unitaires, "DEBUT", date(2020, 9, 30))
    monkeypatch.setattr(unitaires, "FIN", date(2020, 10, 2))


def site() -> Site:
    return Site(
        {
            unitaires.liste_url(date(2020, 9, 30)): LISTE_1,
            unitaires.liste_url(date(2020, 10, 1)): LISTE_2,  # le 2 : pas de liste (404)
            f"{SITE}/{A15}.xml": amdt(A15),
            f"{SITE}/{A16}.xml": amdt(A16),
            f"{SITE}/{A17}.xml": amdt(A17),
        }
    )


def run(root: Path, s: Site, budget: float = 3600, when: datetime = NOW):
    clock = Clock()
    with s.client() as client:
        got = archive_unitaires(
            root,
            client,
            budget=budget,
            horloge=Horloge(now=lambda: when, monotonic=clock.monotonic, sleep=clock.sleep),
        )
    return got, clock


def test_cites_et_chemin() -> None:
    assert list(amendements_cites(LISTE_2.decode().splitlines())) == [
        (A16, 16),
        (A17, 17),
        (A15, 15),
    ]
    assert amendement_path(A15, 15) == Path(
        "an-unitaires/15/AMANR5L15PO59051B0498P0D1", f"{A15}.xml.gz"
    )


def test_listes_puis_amendements_une_fois_au_rythme(tmp_path: Path) -> None:
    s = site()
    got, clock = run(tmp_path, s)
    assert (got.listes, got.nouveaux, got.absents, got.echecs) == (2, 2, 0, 0)
    # 3 listes (dont un 404) + 2 amendements (15e et 16e ; la 17e n'est pas visée)
    assert len(s.gets) == 5
    assert clock.sleeps == [unitaires.PAUSE] * 4  # pas d'attente avant la 1re requête
    stored = tmp_path / amendement_path(A15, 15)
    assert gzip.decompress(stored.read_bytes()) == amdt(A15)
    assert unitaires.liste_url(date(2020, 10, 2)) in unitaires.read_absents(tmp_path)

    got, _ = run(tmp_path, s)
    assert (got.listes, got.nouveaux, got.presents) == (0, 0, 2)
    assert len(s.gets) == 5  # rien de retéléchargé, le 404 pas redemandé


def test_liste_du_jour_attendue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(unitaires, "FIN", date(2026, 12, 31))
    s = site()
    run(tmp_path, s, when=datetime(2020, 10, 1, 12, tzinfo=UTC))
    # Le 1er octobre est encore en cours : sa liste n'est pas prise.
    assert unitaires.liste_url(date(2020, 10, 1)) not in s.gets


def test_recul_puis_reprise(tmp_path: Path) -> None:
    s = site()
    s.fail[f"{SITE}/{A15}.xml"] = 2
    got, clock = run(tmp_path, s)
    assert (got.nouveaux, got.echecs, got.interrompu) == (2, 0, False)
    assert unitaires.RECUL in clock.sleeps and 2 * unitaires.RECUL in clock.sleeps


def test_serveur_indisponible_arrete_le_passage(tmp_path: Path) -> None:
    s = site()
    s.fail[unitaires.liste_url(date(2020, 9, 30))] = 100
    got, _ = run(tmp_path, s)
    assert got.interrompu
    assert len(s.gets) == unitaires.MAX_ERREURS  # rien d'autre tenté
    assert not list(tmp_path.rglob("*.part"))
    s.fail.clear()
    got, _ = run(tmp_path, s)  # le passage suivant reprend
    assert (got.listes, got.nouveaux) == (2, 2)


def test_budget_epuise(tmp_path: Path) -> None:
    got, _ = run(tmp_path, site(), budget=2.5)
    # 3 listes à 1 s d'intervalle épuisent le budget : les amendements attendent.
    assert (got.listes, got.nouveaux, got.restants) == (2, 0, 2)
    got, _ = run(tmp_path, site())
    assert got.nouveaux == 2


def test_un_seul_passage_a_la_fois(tmp_path: Path) -> None:
    verrou = tmp_path / unitaires.PREFIX / ".verrou"
    verrou.parent.mkdir(parents=True)
    s = site()
    with verrou.open("w") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)  # un autre passage tourne
        got, _ = run(tmp_path, s)
        assert got.occupe and s.gets == []
    got, _ = run(tmp_path, s)  # verrou relâché : le passage suivant travaille
    assert (got.occupe, got.listes, got.nouveaux) == (False, 2, 2)


DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_ingest_charge_puis_saute(tmp_path: Path) -> None:
    run(tmp_path, site())
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        nettoyer(conn)
        try:
            got = unitaires.ingest(conn, tmp_path, full=False)
            assert (got.legislatures, got.rows, got.skipped) == (2, 2, 0)
            rows = conn.execute(
                "SELECT legislature, uid, tag FROM raw_an.document WHERE dataset = %s ORDER BY uid",
                (unitaires.DATASET,),
            ).fetchall()
            assert rows == [(15, A15, "amendement"), (16, A16, "amendement")]
            got = unitaires.ingest(conn, tmp_path, full=False)
            assert got.skipped == 2
        finally:
            conn.rollback()
            nettoyer(conn)  # la base locale garde son jeu de la CI


def nettoyer(conn: psycopg.Connection) -> None:
    conn.execute(unitaires.an.DDL)
    conn.execute("DELETE FROM raw_an.document WHERE dataset = %s", (unitaires.DATASET,))
    conn.execute("DELETE FROM meta.import_run WHERE source = %s", (unitaires.SOURCE,))
    conn.commit()
