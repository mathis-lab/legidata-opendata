import os
import subprocess
from pathlib import Path

import psycopg
import pytest

from legidata import liaison
from legidata.db import init_schema

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")


def projet(root: Path) -> Path:
    (root / "models").mkdir(parents=True)
    (root / "models" / "a.sql").write_text("select 1")
    (root / "dbt_project.yml").write_text("name: t")
    return root


def test_empreinte_suit_les_modeles_et_ignore_les_sorties(tmp_path: Path) -> None:
    root = projet(tmp_path / "dbt")
    avant = liaison.empreinte(root)
    for sortie in ("target", "logs", "ci"):
        (root / sortie).mkdir()
        (root / sortie / "x.json").write_text("{}")
    assert liaison.empreinte(root) == avant
    (root / "models" / "a.sql").write_text("select 2")
    assert liaison.empreinte(root) != avant


def test_empreinte_voit_un_renommage(tmp_path: Path) -> None:
    root = projet(tmp_path / "dbt")
    avant = liaison.empreinte(root)
    (root / "models" / "a.sql").rename(root / "models" / "b.sql")
    assert liaison.empreinte(root) != avant


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_build_modeles_ne_relance_pas_un_projet_inchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = projet(tmp_path / "dbt")
    lances: list[list[str]] = []

    def faux_dbt(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        lances.append(args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(liaison.subprocess, "run", faux_dbt)
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()
        assert liaison.build(conn, root, "modeles") == 0  # aucun passage : construit
        assert liaison.build(conn, root, "modeles") == "modèles inchangés " + (
            f"({liaison.empreinte(root)[:12]})"
        )
        assert liaison.build(conn, root, "quotidien") == 0  # le quotidien construit toujours
        (root / "models" / "a.sql").write_text("select 2")
        assert liaison.build(conn, root, "modeles") == 0
        assert len(lances) == 3
        statuts = conn.execute("SELECT status FROM meta.dbt_run").fetchall()
        assert statuts == [("succeeded",)] * 3
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_build_saute_si_un_autre_dbt_tourne(tmp_path: Path) -> None:
    root = projet(tmp_path / "dbt")
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as autre, psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        autre.execute("SELECT pg_advisory_lock(%s)", (liaison.LOCK_KEY,))
        assert liaison.build(conn, root, "quotidien") == "dbt déjà en cours"


def test_empreinte_ignore_les_fichiers_caches(tmp_path: Path) -> None:
    root = projet(tmp_path / "dbt")
    avant = liaison.empreinte(root)
    (root / ".user.yml").write_text("id: x")
    assert liaison.empreinte(root) == avant


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_construite_suit_le_dernier_build_reussi() -> None:
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()
        assert not liaison.construite(conn, "a")  # aucun build
        conn.execute(
            "INSERT INTO meta.dbt_run (empreinte, declencheur, status) VALUES"
            " ('a', 'modeles', 'succeeded'), ('b', 'modeles', 'running')"
        )
        conn.commit()
        assert liaison.construite(conn, "a")  # b pas encore fini
        assert not liaison.construite(conn, "b")
        conn.execute("UPDATE meta.dbt_run SET status = 'failed' WHERE empreinte = 'b'")
        conn.commit()
        assert liaison.construite(conn, "a")  # un échec ne compte pas
        conn.execute(
            "INSERT INTO meta.dbt_run (empreinte, declencheur, status)"
            " VALUES ('b', 'modeles', 'succeeded')"
        )
        conn.commit()
        assert liaison.construite(conn, "b")
        assert not liaison.construite(conn, "a")  # retour en arrière : il faut reconstruire
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_attendre_rend_la_main_une_fois_les_marts_construits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = projet(tmp_path / "dbt")
    assert DATABASE_URL
    url = DATABASE_URL
    with psycopg.connect(url) as conn:
        init_schema(conn)
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()

        def build_pendant_l_attente(_: float) -> None:
            conn.execute(
                "INSERT INTO meta.dbt_run (empreinte, declencheur, status)"
                " VALUES (%s, 'modeles', 'succeeded')",
                (liaison.empreinte(root),),
            )
            conn.commit()

        monkeypatch.setattr(liaison.time, "sleep", build_pendant_l_attente)
        liaison.attendre(url, root)
        assert conn.execute("SELECT count(*) FROM meta.dbt_run").fetchone() == (1,)
        conn.execute("DELETE FROM meta.dbt_run")
        conn.commit()
