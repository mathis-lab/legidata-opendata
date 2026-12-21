"""Amendements AN des 15e et 16e législatures, téléchargés un par un.

Les zips d'amendements de ces deux législatures sont tronqués sur le serveur de l'AN (XML et
JSON, coupés entre 3 et 55 Mo sur 360 à 740 Mo, Range compris ; constaté le 2026-10-27).
L'AN publie aussi chaque amendement seul (`/dyn/opendata/<uid>.xml`, même schéma que dans le
zip) et, chaque jour, la liste de ce qu'elle a publié (`list-publication/publication_<date>.csv`,
lignes `horodatage;url`). Les listes existent depuis fin avril 2020, et le 30/09/2020 l'AN a
republié tout le stock de la 15e : elles couvrent donc les deux législatures.

Deux étapes, reprises d'un passage à l'autre :

1. les listes quotidiennes de `DEBUT` à `FIN`, chacune une fois (une liste passée ne change
   plus) : `an-unitaires/listes/publication_<date>.csv.gz` ;
2. chaque amendement des législatures `LEGISLATURES` cité dans une liste, une fois :
   `an-unitaires/<lég.>/<uid sans numéro>/<uid>.xml.gz`, XML tel que servi.

Un fichier présent est toujours complet (écriture atomique) : un passage interrompu (budget,
coupure, Job tué) reprend au suivant sans rien retélécharger. Un 404 est noté dans
`an-unitaires/absents.json` et retenté après `RETRY_ABSENT`.

Politesse : une requête par `PAUSE` seconde au plus (choix du 2026-10-27, en connaissance du
`Crawl-delay: 30` du robots.txt), et un recul croissant quand le serveur peine (403, 429, 5xx,
coupure), jusqu'à abandonner le passage après `MAX_ERREURS` échecs d'affilée.
"""

import fcntl
import gzip
import json
import logging
import os
import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import IO, cast

import httpx
import psycopg
from lxml import etree

from legidata import an
from legidata.archive import ArchiveError, check_host, fsync_dir
from legidata.db import copy_in

log = logging.getLogger(__name__)

PREFIX = "an-unitaires"
SITE = "https://www.assemblee-nationale.fr/dyn/opendata"
LEGISLATURES = (15, 16)
# Première liste servie (2020-04-27 : 404 ; 2020-04-29 : 200) et fin de la 16e (dissolution du
# 9 juin 2024), avec une marge pour les dernières publications.
DEBUT = date(2020, 4, 27)
FIN = date(2024, 7, 31)
PAUSE = 1.0
RETRY_ABSENT = timedelta(days=30)
# Recul après un échec : RECUL × 2^n secondes, au plus RECUL_MAX.
RECUL = 30.0
RECUL_MAX = 900.0
MAX_ERREURS = 8
MAX_SIZE = 256 << 20  # la plus grosse liste vue (30/09/2020) fait 47 Mo

AMENDEMENT = re.compile(r"/dyn/opendata/(AMANR5L(\d+)[A-Z0-9]+)\.xml$")
NUMERO = re.compile(r"N\d+$")


class Indisponible(ArchiveError):
    """Le serveur refuse ou peine (403, 429, 5xx, coupure) : à retenter plus tard."""


def liste_path(jour: date) -> Path:
    return Path(PREFIX, "listes", f"publication_{jour.isoformat()}.csv.gz")


def liste_url(jour: date) -> str:
    return f"{SITE}/list-publication/publication_{jour.isoformat()}.csv"


def amendement_path(uid: str, legislature: int) -> Path:
    """Un dossier par texte et organe : AMANR5L15PO59051B0498P0D1N000002 → …B0498P0D1/."""
    return Path(PREFIX, str(legislature), NUMERO.sub("", uid), f"{uid}.xml.gz")


def amendement_url(uid: str) -> str:
    return f"{SITE}/{uid}.xml"


def jours(debut: date = DEBUT, fin: date = FIN) -> list[date]:
    return [debut + timedelta(days=n) for n in range((fin - debut).days + 1)]


def amendements_cites(lignes: Iterable[str]) -> Iterator[tuple[str, int]]:
    """(uid, législature) des amendements XML d'une liste de publication."""
    for ligne in lignes:
        url = ligne.rstrip("\r\n").rpartition(";")[2]
        if m := AMENDEMENT.search(url):
            yield m[1], int(m[2])


def inventaire(root: Path, legislatures: Iterable[int] = LEGISLATURES) -> list[tuple[str, int]]:
    """Amendements des législatures voulues cités dans les listes archivées, triés."""
    voulues = set(legislatures)
    found: set[tuple[str, int]] = set()
    for path in sorted((root / PREFIX / "listes").glob("*.csv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as lignes:
            found.update(a for a in amendements_cites(lignes) if a[1] in voulues)
    return sorted(found)


# --- Téléchargement ---------------------------------------------------------------------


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


def fetch(client: httpx.Client, url: str, dest: Path) -> bool:
    """Télécharge `url` vers `dest` (gzip, atomique) ; False sur 404.

    Lève `Indisponible` quand le serveur peine (à retenter), `ArchiveError` sinon.
    """
    check_host(url)
    try:
        response = client.get(url)
    except httpx.TransportError as e:
        raise Indisponible(f"{url} : {e}") from e
    if response.status_code == 404:
        return False
    # 403 / 429 : refus ou limitation de débit ; 5xx : serveur en peine.
    if response.status_code in (403, 429) or response.status_code >= 500:
        raise Indisponible(f"{url} : HTTP {response.status_code}")
    if response.status_code != 200:
        raise ArchiveError(f"{url} : HTTP {response.status_code}")
    body = response.content
    if not body or len(body) > MAX_SIZE:
        raise ArchiveError(f"{url} : taille inattendue ({len(body)} octets)")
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
    return True


@dataclass(slots=True)
class Passage:
    listes: int = 0
    nouveaux: int = 0
    presents: int = 0
    absents: int = 0
    echecs: int = 0
    restants: int = 0
    interrompu: bool = False
    occupe: bool = False  # un autre passage tient le verrou : rien fait


@dataclass(frozen=True, slots=True)
class Horloge:
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    monotonic: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep


class Telechargeur:
    """Télécharge des fichiers un par un : rythme, recul, absents, budget."""

    def __init__(
        self, root: Path, client: httpx.Client, budget: float, horloge: Horloge, pause: float
    ) -> None:
        self.root, self.client, self.horloge, self.pause = root, client, horloge, pause
        self.fin = horloge.monotonic() + budget
        self.absents = read_absents(root)
        self.derniere: float | None = None
        self.erreurs = 0  # échecs d'affilée
        self.passage = Passage()

    def epuise(self) -> bool:
        return self.passage.interrompu or self.horloge.monotonic() >= self.fin

    def absent(self, url: str) -> bool:
        noted = self.absents.get(url)
        if noted is None:
            return False
        return self.horloge.now() - datetime.fromisoformat(noted) < RETRY_ABSENT

    def attendre(self, secondes: float) -> None:
        if secondes > 0:
            self.horloge.sleep(secondes)

    def obtenir(self, url: str, dest: Path) -> bool | None:
        """True : archivé ; False : absent (404) ; None : pas obtenu (échec, budget épuisé)."""
        while not self.epuise():
            if self.derniere is not None:
                self.attendre(self.derniere + self.pause - self.horloge.monotonic())
                if self.epuise():  # le budget a pu passer pendant l'attente
                    return None
            self.derniere = self.horloge.monotonic()
            try:
                found = fetch(self.client, url, self.root / dest)
            except Indisponible as e:
                self.erreurs += 1
                if self.erreurs >= MAX_ERREURS:
                    log.error("%s ; %d échecs d'affilée, passage arrêté", e, self.erreurs)
                    self.passage.interrompu = True
                    return None
                recul = min(RECUL * 2 ** (self.erreurs - 1), RECUL_MAX)
                log.warning("%s ; nouvel essai dans %.0f s", e, recul)
                self.attendre(recul)
                continue
            except (ArchiveError, OSError) as e:
                log.error("échec %s : %s", url, e)
                self.passage.echecs += 1
                return None
            self.erreurs = 0
            if found:
                self.absents.pop(url, None)
            else:
                self.absents[url] = self.horloge.now().isoformat()
                write_absents(self.root, self.absents)
            return found
        return None


def archive_unitaires(
    root: Path,
    client: httpx.Client,
    budget: float,
    aujourd_hui: date | None = None,
    pause: float = PAUSE,
    horloge: Horloge | None = None,
) -> Passage:
    """Listes quotidiennes manquantes, puis amendements manquants, tant que `budget` (s) dure.

    Une liste n'est prise qu'une fois le jour passé (celle du jour grossit encore).
    """
    horloge = horloge or Horloge()
    verrou = root / PREFIX / ".verrou"
    verrou.parent.mkdir(parents=True, exist_ok=True)
    # Un seul passage à la fois (CronJob et Job manuel peuvent se chevaucher) : deux passages
    # doubleraient le rythme et se disputeraient absents.json. Le verrou tombe avec le process.
    with verrou.open("w") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.warning("un autre passage est en cours (%s) : rien à faire", verrou)
            return Passage(occupe=True)
        return _passage(root, client, budget, aujourd_hui, pause, horloge)


def _passage(
    root: Path,
    client: httpx.Client,
    budget: float,
    aujourd_hui: date | None,
    pause: float,
    horloge: Horloge,
) -> Passage:
    t = Telechargeur(root, client, budget, horloge, pause)
    veille = (aujourd_hui or horloge.now().date()) - timedelta(days=1)
    for jour in jours(DEBUT, min(FIN, veille)):
        path, url = liste_path(jour), liste_url(jour)
        if (root / path).exists() or t.absent(url):
            continue
        if t.epuise():
            t.passage.restants += 1
            continue
        got = t.obtenir(url, path)
        if got:
            t.passage.listes += 1
        elif got is None and t.epuise():
            t.passage.restants += 1
    for uid, legislature in inventaire(root):
        path, url = amendement_path(uid, legislature), amendement_url(uid)
        if (root / path).exists():
            t.passage.presents += 1
            continue
        if t.absent(url):
            t.passage.absents += 1
            continue
        if t.epuise():
            t.passage.restants += 1
            continue
        got = t.obtenir(url, path)
        if got:
            t.passage.nouveaux += 1
        elif got is False:
            t.passage.absents += 1
        elif t.epuise():
            t.passage.restants += 1
    write_absents(root, t.absents)
    return t.passage


# --- Chargement -------------------------------------------------------------------------

SOURCE = "an-unitaires"
DATASET = "loi/amendements_unitaires"


def fichiers(root: Path, legislature: int) -> list[Path]:
    return sorted((root / PREFIX / str(legislature)).glob("*/*.xml.gz"))


def load(conn: psycopg.Connection, root: Path, legislature: int, files: list[Path]) -> int:
    """Remplace les amendements unitaires d'une législature (une transaction ; à valider)."""
    conn.execute(
        "DELETE FROM raw_an.document WHERE legislature = %s AND dataset = %s",
        (legislature, DATASET),
    )
    rows = 0
    with (
        conn.cursor() as cur,
        copy_in(
            cur,
            "COPY raw_an.document (archive, legislature, dataset, member, uid, tag, xml, json)"
            " FROM STDIN",
        ) as copy,
    ):
        for path in files:
            with gzip.open(path) as stream:
                for obj in an.split_xml(cast(IO[bytes], stream)):
                    xml = obj.xml.decode("utf-8") if obj.xml is not None else None
                    copy.write_row(
                        (str(path.relative_to(root)), legislature, DATASET, path.name, obj.uid,
                         obj.tag, xml, None)
                    )  # fmt: skip
                    rows += 1
    log.info("raw_an.document %s (%de) : %d objets", DATASET, legislature, rows)
    return rows


@dataclass(frozen=True, slots=True)
class Charge:
    legislatures: int
    rows: int
    skipped: int


def ingest(conn: psycopg.Connection, root: Path, full: bool) -> Charge:
    """Charge les amendements unitaires de chaque législature ; un import_run par législature.

    Le téléchargement s'étale sur des jours : un passage est identifié par le nombre de
    fichiers (`an-unitaires/15@123456`). En incrémental, un passage déjà chargé est sauté.
    """
    conn.execute(an.DDL)
    conn.commit()
    loaded = rows = skipped = 0
    failures = []
    for legislature in LEGISLATURES:
        files = fichiers(root, legislature)
        if not files:
            continue
        archive = f"{PREFIX}/{legislature}@{len(files)}"
        if not full and an.already_loaded_source(conn, SOURCE, archive):
            skipped += 1
            continue
        row = conn.execute(
            "INSERT INTO meta.import_run (source, mode, archive) VALUES (%s, %s, %s) RETURNING id",
            (SOURCE, "full" if full else "incremental", archive),
        ).fetchone()
        assert row
        run_id = row[0]
        conn.commit()
        try:
            count = load(conn, root, legislature, files)
            conn.execute(
                "UPDATE meta.import_run SET status = 'succeeded', finished_at = now(),"
                " rows_loaded = %s WHERE id = %s",
                (count, run_id),
            )
            conn.commit()
        except (psycopg.Error, etree.LxmlError, OSError, EOFError, ValueError) as e:
            conn.rollback()
            conn.execute(
                "UPDATE meta.import_run SET status = 'failed', finished_at = now(), error = %s"
                " WHERE id = %s",
                (str(e)[:2000], run_id),
            )
            conn.commit()
            log.error("%s : %s", archive, e)
            failures.append(archive)
            continue
        loaded += 1
        rows += count
    if failures:
        raise an.AnError(f"{len(failures)} législature(s) en échec : {', '.join(failures)}")
    return Charge(loaded, rows, skipped)
