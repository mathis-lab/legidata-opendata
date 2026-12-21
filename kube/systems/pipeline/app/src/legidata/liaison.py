"""`dbt build` dans le cluster, journalisé dans meta.dbt_run.

Deux déclencheurs : le passage quotidien (après les ingestions) construit toujours ; le
passage « modèles » (CronJob fréquent) ne construit que si le projet dbt de l'image diffère
de celui du dernier passage terminé, c'est-à-dire après un déploiement qui change les modèles.
Un verrou consultatif Postgres empêche deux `dbt build` en même temps.
"""

import hashlib
import logging
import subprocess
import time
from pathlib import Path

import psycopg

# Clé du verrou consultatif (pg_try_advisory_lock), propre à dbt.
LOCK_KEY = 4_242_001
# Ce qui ne change pas le résultat de dbt : sorties, paquets, fixture de la CI ; les fichiers
# cachés aussi (.user.yml, écrit par dbt).
IGNORED = {"target", "logs", "dbt_packages", "ci", "__pycache__"}


def empreinte(project_dir: Path) -> str:
    """SHA-256 des fichiers du projet dbt (chemins relatifs + contenus), dans un ordre stable."""
    h = hashlib.sha256()
    for path in sorted(project_dir.rglob("*")):
        rel = path.relative_to(project_dir)
        if not path.is_file() or any(p in IGNORED or p.startswith(".") for p in rel.parts):
            continue
        h.update(rel.as_posix().encode() + b"\0")
        h.update(path.read_bytes() + b"\0")
    return h.hexdigest()


def derniere_empreinte(conn: psycopg.Connection) -> str | None:
    """Empreinte du dernier passage terminé (réussi ou non) ; un passage tué reste `running`."""
    row = conn.execute(
        "SELECT empreinte FROM meta.dbt_run WHERE status <> 'running'"
        " ORDER BY started_at DESC, id DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def construite(conn: psycopg.Connection, empreinte_: str) -> bool:
    """Le dernier build réussi a-t-il cette empreinte ? (marts à jour pour ce projet dbt)"""
    row = conn.execute(
        "SELECT empreinte = %s FROM meta.dbt_run WHERE status = 'succeeded'"
        " ORDER BY started_at DESC, id DESC LIMIT 1",
        (empreinte_,),
    ).fetchone()
    conn.rollback()
    return bool(row and row[0])


def attendre(database_url: str, project_dir: Path, pause: float = 30) -> None:
    """Attend que les marts soient construits avec ce projet dbt (initContainer de l'API).

    Sans limite de temps : pendant l'attente, l'ancien pod de l'API sert toujours le site.
    Base injoignable ou table absente : on réessaie au tour suivant.
    """
    actuelle = empreinte(project_dir)
    while True:
        try:
            with psycopg.connect(database_url) as conn:
                if construite(conn, actuelle):
                    return
            logging.info("marts pas encore construits avec %s, attente", actuelle[:12])
        except psycopg.Error as e:
            logging.warning("lecture de meta.dbt_run impossible : %s", e)
        time.sleep(pause)


def build(conn: psycopg.Connection, project_dir: Path, declencheur: str) -> str | int:
    """Lance `dbt build` si besoin. Rend le code de sortie de dbt, ou la raison du saut."""
    locked = conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()
    conn.commit()
    if not (locked and locked[0]):
        return "dbt déjà en cours"
    try:
        actuelle = empreinte(project_dir)
        if declencheur == "modeles" and derniere_empreinte(conn) == actuelle:
            return f"modèles inchangés ({actuelle[:12]})"
        row = conn.execute(
            "INSERT INTO meta.dbt_run (empreinte, declencheur) VALUES (%s, %s) RETURNING id",
            (actuelle, declencheur),
        ).fetchone()
        assert row
        conn.commit()
        code = subprocess.run(["dbt", "build", "--project-dir", str(project_dir)]).returncode
        conn.execute(
            "UPDATE meta.dbt_run SET finished_at = now(), status = %s WHERE id = %s",
            ("succeeded" if code == 0 else "failed", row[0]),
        )
        conn.commit()
        return code
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
        conn.commit()
