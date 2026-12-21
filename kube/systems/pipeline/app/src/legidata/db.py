from collections.abc import Buffer
from contextlib import AbstractContextManager
from importlib.resources import files
from typing import Any

import psycopg
from psycopg import sql
from psycopg.copy import Copy, LibpqWriter
from psycopg.generators import copy_to

# Données COPY envoyées entre deux vidages forcés du tampon libpq.
FLUSH_EVERY = 8 << 20
# Morceau maximal passé à libpq d'un coup (psycopg découpe pareil, cf. #255).
PUT_MAX = 128 << 10


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url, autocommit=False)


def init_schema(conn: psycopg.Connection) -> None:
    """Crée les schémas bruts et le journal d'import. Idempotent."""
    sql = files("legidata.sql").joinpath("001_init.sql").read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql.encode())
    conn.commit()


class FlushingWriter(LibpqWriter):
    """Writer COPY à mémoire bornée.

    Hors macOS, psycopg confie les données à libpq sans attendre qu'elles partent : la
    connexion étant non bloquante, le tampon de libpq grossit tant que Postgres lit moins
    vite qu'on n'envoie (Ameli : +550 Mo pour 576 Mo envoyés). On force un vidage, qui
    attend le serveur, tous les FLUSH_EVERY octets.
    """

    def __init__(self, cursor: psycopg.Cursor[Any]):
        super().__init__(cursor)
        self._unflushed = 0

    def write(self, data: Buffer) -> None:
        view = memoryview(data)
        for start in range(0, len(view), PUT_MAX):
            chunk = view[start : start + PUT_MAX]
            self._unflushed += len(chunk)
            flush = self._unflushed >= FLUSH_EVERY
            if flush:
                self._unflushed = 0
            self.connection.wait(copy_to(self._pgconn, chunk, flush=flush))


def copy_in(
    cur: psycopg.Cursor[Any], statement: str | sql.Composed
) -> AbstractContextManager[Copy]:
    """`cur.copy(statement)` avec un tampon d'envoi borné (voir FlushingWriter)."""
    return cur.copy(statement, writer=FlushingWriter(cur))
