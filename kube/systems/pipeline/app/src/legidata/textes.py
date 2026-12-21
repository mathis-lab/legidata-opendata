"""Texte des projets et propositions de loi, archivé depuis les sites des deux assemblées.

L'open data AN et Sénat publie les amendements, pas le texte qu'ils modifient : ce texte n'est
servi que par www.assemblee-nationale.fr et www.senat.fr, une page HTML par texte (décision du
2026-10-25). On archive d'abord les textes visés par au moins un amendement (zips et fichiers
unitaires d'amendements AN, dump Ameli), puis toutes les versions d'un texte de loi : déposé,
de commission, adopté, même sans amendement (« git de la loi », décision du 2026-10-30). Ces
versions viennent des documents des dossiers législatifs AN et des textes du dump Dosleg. Les
listes sont lues dans l'archive brute : l'archivage n'a pas accès à Postgres.

Politesse : un document à la fois, `PAUSE` secondes entre deux requêtes, et un budget de
durée par passage (le premier passage, ~6 000 textes, s'étale sur plusieurs nuits).
Rangement : `textes/<an|senat>/<clé>.html.gz` (HTML tel que servi, compressé) + fiche `.json`.
Un texte archivé ne l'est qu'une fois (un numéro de texte ne change pas de contenu). Un 404
est noté dans `textes/absents.json` et retenté après `RETRY_ABSENT`.
"""

import gzip
import hashlib
import json
import logging
import os
import re
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, cast

import httpx
from lxml import etree

from legidata import an, unitaires
from legidata.archive import (
    ArchiveError,
    Downloaded,
    check_host,
    fsync_dir,
    versions,
    write_sidecar,
)
from legidata.senat import CLIENT_ENCODING, COPY, unquote

log = logging.getLogger(__name__)

PREFIX = "textes"
AN_SITE = "https://www.assemblee-nationale.fr"
SENAT_SITE = "https://www.senat.fr"
PAUSE = 5.0
RETRY_ABSENT = timedelta(days=30)
# Le plus gros texte vu (PLF à l'AN) fait ~8 Mo : au-delà, ce n'est pas une page de texte.
MAX_SIZE = 64 << 20
# Ameli : seuls les premiers champs d'une ligne COPY servent (identifiants) ; le reste d'une
# ligne géante (dispositif, objet) n'est pas gardé en mémoire.
MAX_HEAD = 1 << 16


@dataclass(frozen=True, slots=True, order=True)
class Texte:
    """Un texte à archiver : `cle` est son nom de fichier, unique par assemblée."""

    assemblee: str  # an | senat
    cle: str  # PRJLANR5L17B0324 | pjl20-551
    url: str

    @property
    def path(self) -> Path:
        return Path(PREFIX, self.assemblee, f"{self.cle}.html.gz")


# --- URL --------------------------------------------------------------------------------

AN_UID = re.compile(r"^(?P<type>[A-Z]+)ANR5L(?P<leg>\d+)B(?P<serie>TC|TA)?(?P<num>\d+)$")
# 14e législature : absente de /dyn/opendata, servie par les pages d'avant 2017 (.asp).
AN_L14 = {
    ("PRJL", None): "projets/pl{num}.asp",
    ("PION", None): "propositions/pion{num}.asp",
    ("PNRE", None): "propositions/pion{num}.asp",
    (None, "TC"): "ta-commission/r{num}-a0.asp",
    (None, "TA"): "ta/ta{num}.asp",
}


def an_texte(uid: str) -> Texte | None:
    """Page du texte AN `uid` (ex. PRJLANR5L17B0324), ou None si sa forme est inconnue."""
    m = AN_UID.match(uid)
    if not m:
        return None
    legislature = int(m["leg"])
    if legislature >= 15:
        return Texte("an", uid, f"{AN_SITE}/dyn/opendata/{uid}.html")
    if legislature != 14:
        return None
    serie = m["serie"]
    pattern = AN_L14.get((None, serie) if serie else (m["type"], None))
    if pattern is None:
        return None
    return Texte("an", uid, f"{AN_SITE}/14/{pattern.format(num=m['num'])}")


# Ameli txt_ameli.natid : 1 projet, 4 organique, 5 constitutionnel ; 2, 7, 8 propositions de
# loi (ordinaire, organique, constitutionnelle) ; 3 proposition de résolution.
SENAT_NATURE = {1: "pjl", 4: "pjl", 5: "pjl", 2: "ppl", 7: "ppl", 8: "ppl", 3: "ppr"}


def senat_texte(natid: int, num: str, session: int) -> Texte | None:
    """Page du texte Sénat n° `num` de la session ouverte en `session` : /leg/pjl20-551.html.

    `num` peut porter une mention (« 387 rect. ») : la page est celle du numéro.
    """
    nature = SENAT_NATURE.get(natid)
    digits = re.match(r"\s*(\d+)", num)
    if nature is None or digits is None or not 1958 <= session <= 2999:
        return None
    cle = f"{nature}{session % 100:02d}-{int(digits[1]):03d}"
    return Texte("senat", cle, f"{SENAT_SITE}/leg/{cle}.html")


# --- Inventaire -------------------------------------------------------------------------

AN_REFS = {"texteLegislatifRef", "refTexteLegislatif"}


def an_refs(stream: IO[bytes]) -> Iterator[str]:
    """Textes visés par les amendements d'un fichier XML AN (un ou plusieurs amendements)."""
    for _, elem in etree.iterparse(stream, events=("end",), huge_tree=True):
        name = an.local(elem.tag)
        if name in AN_REFS and elem.text and elem.text.strip():
            yield elem.text.strip()
        elif name == "amendement":
            # Mémoire bornée sur un gros fichier : l'amendement lu et ses frères sont libérés.
            elem.clear()
            parent = elem.getparent()
            if parent is not None:
                while elem.getprevious() is not None:
                    del parent[0]


def an_uids(root: Path) -> set[str]:
    """Textes visés par un amendement, dans la dernière version de chaque jeu AN archivé."""
    uids: set[str] = set()
    for dataset in an.datasets(root):
        if dataset.fmt != "xml" or "amendement" not in dataset.stem.lower():
            continue
        before = len(uids)
        with zipfile.ZipFile(dataset.path) as archive:
            for member in archive.infolist():
                if member.is_dir() or not member.filename.endswith(".xml"):
                    continue
                with archive.open(member) as stream:
                    uids.update(an_refs(stream))
        log.info("%s (%de) : %d textes", dataset.stem, dataset.legislature, len(uids) - before)
    # 15e et 16e : amendements téléchargés un par un (zips tronqués, cf. unitaires.py).
    for legislature in unitaires.LEGISLATURES:
        before = len(uids)
        for path in unitaires.fichiers(root, legislature):
            with gzip.open(path) as stream:
                uids.update(an_refs(cast(IO[bytes], stream)))
        log.info("%s (%de) : %d textes", unitaires.PREFIX, legislature, len(uids) - before)
    return uids


def copy_rows(
    stream: IO[bytes], wanted: dict[str, tuple[str, ...]]
) -> Iterator[tuple[str, dict[str, str | None]]]:
    """Lignes des blocs COPY d'un dump pg_dump : (table, {colonne voulue: valeur}).

    Seuls les champs entiers des `MAX_HEAD` premiers octets d'une ligne sont lus : les
    colonnes voulues doivent être des identifiants placés avant les champs texte géants.
    """
    encoding = "utf-8"
    table: str | None = None
    index: dict[str, int] = {}
    while line := stream.readline(MAX_HEAD):
        complete = line.endswith(b"\n")
        if not complete:  # reste d'une ligne géante : sauté sans le garder
            while (rest := stream.readline(MAX_HEAD)) and not rest.endswith(b"\n"):
                pass
        if table is None:
            text = line.decode("ascii", errors="replace").rstrip("\r\n")
            if m := CLIENT_ENCODING.match(text):
                encoding = {"LATIN1": "latin-1", "UTF8": "utf-8"}.get(m[1], m[1])
            elif (m := COPY.match(text)) and unquote(m[1]) in wanted:
                table = unquote(m[1])
                columns = [unquote(c.strip()) for c in m[2].split(",")]
                missing = set(wanted[table]) - set(columns)
                if missing:
                    raise ArchiveError(f"COPY {table} sans colonne {sorted(missing)}")
                index = {c: columns.index(c) for c in wanted[table]}
            continue
        if line.rstrip(b"\r\n") == b"\\.":
            table = None
            continue
        fields = line.decode(encoding).rstrip("\r\n").split("\t")
        if not complete:
            fields = fields[:-1]
        if any(i >= len(fields) for i in index.values()):
            log.warning("ligne %s trop longue, ignorée", table)
            continue
        yield table, {c: None if fields[i] == "\\N" else fields[i] for c, i in index.items()}
    if table is not None:
        raise ArchiveError(f"COPY {table} non terminé (dump tronqué ?)")


AMELI_COLUMNS = {
    "amd": ("txtid",),
    "txt_ameli": ("id", "num", "natid", "sesdepid"),
    "ses": ("id", "ann"),
}


def senat_textes(root: Path) -> set[Texte]:
    """Textes visés par un amendement, d'après le dernier dump Ameli archivé."""
    found = versions(root / "senat" / "ameli")
    if not found:
        raise ArchiveError(f"aucune version d'Ameli dans {root / 'senat' / 'ameli'}")
    amended: set[str] = set()
    txt: dict[str, dict[str, str | None]] = {}
    sessions: dict[str, int] = {}
    with zipfile.ZipFile(found[-1]) as archive:
        sql = [m for m in archive.infolist() if m.filename.endswith(".sql")]
        if len(sql) != 1:
            raise ArchiveError(f"un seul .sql attendu dans {found[-1]}")
        with archive.open(sql[0]) as stream:
            for table, row in copy_rows(stream, AMELI_COLUMNS):
                if table == "amd" and row["txtid"]:
                    amended.add(row["txtid"])
                elif table == "txt_ameli" and row["id"]:
                    txt[row["id"]] = row
                elif table == "ses" and row["id"] and row["ann"]:
                    sessions[row["id"]] = int(row["ann"])
    textes = set()
    for txtid in amended:
        found_txt = txt.get(txtid)
        if found_txt is None:
            continue
        session = sessions.get(found_txt["sesdepid"] or "")
        num, natid = found_txt["num"], found_txt["natid"]
        if session is None or not num or not natid or not natid.isdigit():
            continue
        if texte := senat_texte(int(natid), num, session):
            textes.add(texte)
    log.info("ameli : %d textes amendés, %d pages", len(amended), len(textes))
    return textes


# Documents AN d'un texte de loi : déposé (B), de commission (BTC), adopté (BTA). Le TAP
# (texte adopté provisoire) double le TA.
AN_LOI = re.compile(r"\bloi\b", re.IGNORECASE)
AN_VERSION = re.compile(r"ANR5L\d+B(TC|TA)?\d+$")


def an_lois(root: Path) -> set[str]:
    """Textes de loi déposés à l'AN, d'après les documents des dossiers législatifs archivés."""
    uids: set[str] = set()
    for dataset in an.datasets(root):
        if dataset.fmt != "xml" or "dossiers_legislatifs" not in dataset.stem.lower():
            continue
        before = len(uids)
        for _, obj in an.objects(dataset.path, "xml"):
            if obj.tag != "document" or not obj.uid or not AN_VERSION.search(obj.uid):
                continue
            assert obj.xml is not None
            denomination = etree.fromstring(obj.xml).xpath(
                "string(./*[local-name()='denominationStructurelle'])"
            )
            if AN_LOI.search(str(denomination)):
                uids.add(obj.uid)
        log.info(
            "%s (%de) : %d textes de loi", dataset.stem, dataset.legislature, len(uids) - before
        )
    return uids


# Dosleg texte.texurl : page du texte sur www.senat.fr/leg/ (ppl24-108.html, tas24-041.html).
# Les autres formes renvoient vers l'AN, un rapport ou une page d'avant 1998.
DOSLEG_COLUMNS: dict[str, tuple[str, ...]] = {"texte": ("texurl",)}
SENAT_SIGNET = re.compile(r"^\s*((?:ppl|pjl|tas)\d{2}-\d{3,})\.html\s*$")


def senat_lois(root: Path) -> set[Texte]:
    """Textes de loi du Sénat (déposés, de commission, adoptés), d'après le dernier dump Dosleg."""
    found = versions(root / "senat" / "dosleg")
    if not found:
        raise ArchiveError(f"aucune version de Dosleg dans {root / 'senat' / 'dosleg'}")
    textes = set()
    with zipfile.ZipFile(found[-1]) as archive:
        sql = [m for m in archive.infolist() if m.filename.endswith(".sql")]
        if len(sql) != 1:
            raise ArchiveError(f"un seul .sql attendu dans {found[-1]}")
        with archive.open(sql[0]) as stream:
            for _, row in copy_rows(stream, DOSLEG_COLUMNS):
                if row["texurl"] and (m := SENAT_SIGNET.match(row["texurl"])):
                    textes.add(Texte("senat", m[1], f"{SENAT_SITE}/leg/{m[1]}.html"))
    log.info("dosleg : %d textes de loi", len(textes))
    return textes


def inventaire(root: Path) -> list[Texte]:
    """Textes amendés, puis les autres versions des textes de loi, dans un ordre stable.

    Les textes amendés passent en premier : le budget d'un passage va d'abord à eux, puis aux
    versions adoptées, de commission, déposées (`priorite`).
    """
    amendes: set[Texte] = set()
    autres: set[Texte] = set()
    unknown = 0
    for uids, dest in ((an_uids(root), amendes), (an_lois(root), autres)):
        for uid in uids:
            if texte := an_texte(uid):
                dest.add(texte)
            else:
                unknown += 1
    if unknown:
        log.warning("an : %d textes de forme inconnue, ignorés", unknown)
    amendes |= senat_textes(root)
    autres |= senat_lois(root)
    return sorted(amendes) + sorted(autres - amendes, key=lambda t: (priorite(t), t))


def priorite(texte: Texte) -> int:
    """Rang d'une version non amendée : textes adoptés, puis de commission, puis déposés.

    Les adoptés (TA de l'AN, « tas » du Sénat) sont les tags de la navette ; les dépôts,
    nombreux et souvent sans suite, passent en dernier.
    """
    if re.search(r"BTA\d+$", texte.cle) or texte.cle.startswith("tas"):
        return 0
    if re.search(r"BTC\d+$", texte.cle):
        return 1
    return 2


# --- Archivage --------------------------------------------------------------------------


def absents_file(root: Path) -> Path:
    return root / PREFIX / "absents.json"


def read_absents(root: Path) -> dict[str, str]:
    path = absents_file(root)
    if not path.exists():
        return {}
    data: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return data


def write_absents(root: Path, absents: dict[str, str]) -> None:
    path = absents_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(absents, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    part.replace(path)


def fetch(client: httpx.Client, texte: Texte, root: Path, now: datetime) -> bool:
    """Télécharge un texte ; False s'il n'existe pas (404). Écriture atomique, compressée."""
    check_host(texte.url)
    response = client.get(texte.url)
    if response.status_code == 404:
        return False
    response.raise_for_status()
    body = response.content
    if not body or len(body) > MAX_SIZE:
        raise ArchiveError(f"{texte.url} : taille inattendue ({len(body)} octets)")
    dest = root / texte.path
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with part.open("wb") as out:
            out.write(gzip.compress(body, mtime=0))
            out.flush()
            os.fsync(out.fileno())
        part.replace(dest)
        fsync_dir(dest.parent)
    finally:
        part.unlink(missing_ok=True)
    headers = {
        k: response.headers[k]
        for k in ("etag", "last-modified", "content-type")
        if k in response.headers
    }
    got = Downloaded(len(body), hashlib.sha256(body).hexdigest(), headers)
    write_sidecar(dest, str(response.url), got, now)
    return True


@dataclass(slots=True)
class Passage:
    nouveaux: int = 0
    presents: int = 0
    absents: int = 0
    echecs: int = 0
    restants: int = 0


def archive_textes(
    root: Path,
    client: httpx.Client,
    textes: Iterable[Texte],
    budget: float,
    pause: float = PAUSE,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Passage:
    """Archive les textes pas encore archivés, un par un, tant que `budget` (s) n'est pas épuisé.

    Une erreur sur un texte (réseau, 5xx) n'arrête pas le passage : il sera retenté au suivant.
    """
    start = monotonic()
    absents = read_absents(root)
    passage = Passage()
    first = True
    for texte in textes:
        if (root / texte.path).exists():
            passage.presents += 1
            continue
        noted = absents.get(texte.url)
        if noted and now() - datetime.fromisoformat(noted) < RETRY_ABSENT:
            passage.absents += 1
            continue
        if monotonic() - start >= budget:
            passage.restants += 1
            continue
        if not first:
            sleep(pause)
        first = False
        try:
            if fetch(client, texte, root, now()):
                passage.nouveaux += 1
                absents.pop(texte.url, None)
            else:
                passage.absents += 1
                absents[texte.url] = now().isoformat()
                write_absents(root, absents)
        except (httpx.HTTPError, ArchiveError, OSError) as e:
            log.error("échec %s : %s", texte.url, e)
            passage.echecs += 1
    write_absents(root, absents)
    return passage
