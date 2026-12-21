import os

import psycopg
import pytest

from legidata.db import init_schema

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_init_schema_is_idempotent() -> None:
    assert DATABASE_URL
    with psycopg.connect(DATABASE_URL) as conn:
        init_schema(conn)
        init_schema(conn)
        row = conn.execute(
            "SELECT count(*) FROM information_schema.schemata"
            " WHERE schema_name IN ('raw_an', 'raw_senat', 'raw_dila', 'meta')"
        ).fetchone()
        assert row == (4,)


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_copy_in_flushes_regularly(monkeypatch: pytest.MonkeyPatch) -> None:
    import legidata.db as db

    flushes: list[bool] = []
    real_copy_to = db.copy_to

    def recording_copy_to(pgconn, buffer, flush=True):  # type: ignore[no-untyped-def]
        flushes.append(flush)
        return real_copy_to(pgconn, buffer, flush=flush)

    monkeypatch.setattr(db, "copy_to", recording_copy_to)
    monkeypatch.setattr(db, "FLUSH_EVERY", 1 << 20)
    assert DATABASE_URL
    line = b"x" * 1000 + b"\n"
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE t (v text)")
        with db.copy_in(cur, "COPY t (v) FROM STDIN") as copy:
            for _ in range(5000):  # ~5 Mo
                copy.write(line)
        assert cur.execute("SELECT count(*) FROM t").fetchone() == (5000,)
    assert 4 <= sum(flushes) <= 5
