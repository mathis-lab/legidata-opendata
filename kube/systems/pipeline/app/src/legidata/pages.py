"""Chargement des textes archivés (pages HTML AN et Sénat) dans raw_textes, tels que publiés.

Une page HTML n'a pas de structure juridique lisible directement : on la découpe en blocs,
dans l'ordre de lecture (un paragraphe, une cellule, un titre…), avec le texte du bloc et ce
que la page en dit (balise, classe, id, pastille d'alinéa du Sénat). Aucune interprétation ici :
le repérage des articles et la numérotation des alinéas se font dans dbt, testés.

Le découpage suit les éléments de bloc : le texte d'un élément est rattaché au bloc le plus
proche qui le contient, et le texte d'un bloc qui contient d'autres blocs (« <div>Article 1er
<p>…</p></div> ») forme son propre bloc. Scripts, styles, menus et pied de page sont ignorés.

Chaque passage recharge tout (quelques milliers de pages, une transaction par assemblée).
"""

import gzip
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg
from lxml import etree, html

from legidata.archive import read_sidecar
from legidata.db import copy_in
from legidata.textes import PREFIX

log = logging.getLogger(__name__)

SOURCES = {"textes-an": "an", "textes-senat": "senat"}

DDL = """
CREATE TABLE IF NOT EXISTS raw_textes.page (
    assemblee text NOT NULL,  -- an | senat
    cle       text NOT NULL,  -- PRJLANR5L17B0324 | pjl20-551
    url       text NOT NULL,
    archive   text NOT NULL,  -- chemin dans l'archive brute
    blocs     integer NOT NULL,
    PRIMARY KEY (assemblee, cle)
);
CREATE TABLE IF NOT EXISTS raw_textes.bloc (
    assemblee text    NOT NULL,
    cle       text    NOT NULL,
    ordre     integer NOT NULL,  -- rang dans la page, à partir de 1
    balise    text    NOT NULL,
    classe    text,
    ident     text,              -- attribut id
    pastille  text,              -- attribut data-pastille (Sénat : numéro d'alinéa)
    texte     text    NOT NULL,
    PRIMARY KEY (assemblee, cle, ordre)
);
"""

BLOCK = frozenset(
    {
        "address", "article", "blockquote", "caption", "dd", "div", "dl", "dt", "figcaption",
        "h1", "h2", "h3", "h4", "h5", "h6", "li", "main", "ol", "p", "pre", "section",
        "table", "tbody", "td", "th", "thead", "tfoot", "tr", "ul", "body", "center",
    }
)  # fmt: skip
SKIP = frozenset({"head", "script", "style", "noscript", "nav", "header", "footer"})
CHARSET = re.compile(rb"""charset=["']?([\w-]+)""")
SPACES = re.compile(r"\s+")
# Sans huge_tree, libxml2 abandonne en silence ce qui dépasse 256 niveaux d'imbrication.
PARSER = html.HTMLParser(huge_tree=True)


class PageError(RuntimeError):
    """Page archivée illisible."""


@dataclass(frozen=True, slots=True)
class Bloc:
    ordre: int
    balise: str
    classe: str | None
    ident: str | None
    pastille: str | None
    texte: str


def decode(raw: bytes) -> str:
    """Les pages AN d'avant 2017 sont en windows-1252, le reste en UTF-8 : la page le dit."""
    found = CHARSET.search(raw[:4096])
    encoding = found[1].decode("ascii").lower() if found else "utf-8"
    try:
        return raw.decode(encoding, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def blocs(raw: bytes) -> list[Bloc]:
    """Blocs de texte d'une page, dans l'ordre de lecture."""
    text = decode(raw)
    if not text.strip():
        return []
    try:
        root = html.document_fromstring(text, parser=PARSER)
    except (etree.ParserError, ValueError) as e:
        raise PageError(str(e)) from e
    out: list[Bloc] = []
    buffer: list[str] = []

    def emit(owner: etree._Element) -> None:
        content = SPACES.sub(" ", "".join(buffer)).strip()
        buffer.clear()
        if content:
            out.append(
                Bloc(
                    ordre=len(out) + 1,
                    balise=str(owner.tag),
                    classe=owner.get("class") or None,
                    ident=owner.get("id") or None,
                    pastille=owner.get("data-pastille") or None,
                    texte=content,
                )
            )

    # Parcours itératif : pas de limite de récursion sur une page très imbriquée.
    stack: list[tuple[etree._Element, etree._Element, bool]] = [(root, root, False)]
    while stack:
        el, owner, done = stack.pop()
        if done:
            # Fin d'un élément : clôt son bloc, puis sa queue revient au bloc parent.
            if el.tag in BLOCK:
                emit(el)
            if el.tail:
                buffer.append(el.tail)
            continue
        if not isinstance(el.tag, str) or el.tag in SKIP:
            if el.tail:
                buffer.append(el.tail)
            continue
        if el.tag in BLOCK:
            emit(owner)
            owner = el
        elif el.tag == "br":
            buffer.append(" ")
        if el.text:
            buffer.append(el.text)
        stack.append((el, owner, True))
        stack.extend((child, owner, False) for child in reversed(el))
    emit(root)
    return out


@dataclass(frozen=True, slots=True)
class Page:
    cle: str
    url: str
    path: Path


def pages(root: Path, assemblee: str) -> list[Page]:
    found = []
    for path in sorted((root / PREFIX / assemblee).glob("*.html.gz")):
        url = read_sidecar(path).get("url")
        if not isinstance(url, str):
            raise PageError(f"{path} : fiche sans url")
        found.append(Page(path.name.removesuffix(".html.gz"), url, path))
    return found


def page_blocs(path: Path) -> list[Bloc]:
    try:
        raw = gzip.decompress(path.read_bytes())
    except (OSError, EOFError) as e:
        raise PageError(f"{path} : {e}") from e
    return blocs(raw)


def load(conn: psycopg.Connection, root: Path, assemblee: str) -> tuple[int, int]:
    """Remplace les pages et blocs d'une assemblée (une transaction ; à valider)."""
    found = pages(root, assemblee)
    if not found:
        raise PageError(f"aucun texte archivé dans {root / PREFIX / assemblee}")
    conn.execute("DELETE FROM raw_textes.bloc WHERE assemblee = %s", (assemblee,))
    conn.execute("DELETE FROM raw_textes.page WHERE assemblee = %s", (assemblee,))
    rows = 0
    with conn.cursor() as cur:
        with copy_in(
            cur,
            "COPY raw_textes.bloc (assemblee, cle, ordre, balise, classe, ident, pastille, texte)"
            " FROM STDIN",
        ) as copy:
            counts = []
            for page in found:
                got = page_blocs(page.path)
                for b in got:
                    copy.write_row(
                        (assemblee, page.cle, b.ordre, b.balise, b.classe, b.ident, b.pastille,
                         b.texte)
                    )  # fmt: skip
                counts.append(len(got))
                rows += len(got)
        with copy_in(
            cur, "COPY raw_textes.page (assemblee, cle, url, archive, blocs) FROM STDIN"
        ) as copy:
            for page, count in zip(found, counts, strict=True):
                copy.write_row(
                    (assemblee, page.cle, page.url, str(page.path.relative_to(root)), count)
                )
    log.info("raw_textes %s : %d pages, %d blocs", assemblee, len(found), rows)
    return len(found), rows


def ingest(conn: psycopg.Connection, source: str, root: Path) -> tuple[int, int]:
    """Recharge une assemblée ; journalisé dans meta.import_run. Lève l'erreur en échec."""
    assemblee = SOURCES[source]
    conn.execute(DDL)
    conn.commit()
    row = conn.execute(
        "INSERT INTO meta.import_run (source, mode, archive) VALUES (%s, 'full', %s) RETURNING id",
        (source, f"{PREFIX}/{assemblee}"),
    ).fetchone()
    assert row
    run_id = row[0]
    conn.commit()
    try:
        count, rows = load(conn, root, assemblee)
    except (PageError, psycopg.Error) as e:
        conn.rollback()
        conn.execute(
            "UPDATE meta.import_run SET status = 'failed', finished_at = now(), error = %s"
            " WHERE id = %s",
            (str(e)[:2000], run_id),
        )
        conn.commit()
        raise
    conn.execute(
        "UPDATE meta.import_run SET status = 'succeeded', finished_at = now(), rows_loaded = %s"
        " WHERE id = %s",
        (rows, run_id),
    )
    conn.commit()
    return count, rows
