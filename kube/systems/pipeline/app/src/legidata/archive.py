"""Archive brute : télécharge les fichiers des sources officielles vers LEGIDATA_ARCHIVE_DIR.

Deux familles de fichiers :

- **Immuables** (DILA) : un dump global puis un delta par publication, chacun sous un nom
  unique. Tout fichier listé et absent de l'archive est téléchargé ; rien n'est jamais
  supprimé (les deltas disparaissent du serveur).
- **Instantanés** (Sénat, AN) : un fichier régénéré sous la même URL. Une version est gardée
  quand son contenu change (sha256) ; les anciennes versions sont élaguées (`KEEP_LAST`
  dernières + la première de chaque mois), le plus récent contenant tout l'historique.

Chaque fichier archivé a une fiche `<fichier>.json` (URL, taille, sha256, en-têtes HTTP).
Écriture atomique (`.part` puis renommage) : un fichier présent est toujours complet.
"""

import hashlib
import json
import logging
import os
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx
import lxml.html

log = logging.getLogger(__name__)

# Seuls hôtes joignables : la CNP de l'archivage (kube/systems/pipeline/archive-networkpolicy.yaml)
# applique la même liste. Une redirection ailleurs est refusée. Les sites des deux assemblées
# servent le texte des projets et propositions, absent de leur open data (décision du
# 2026-10-25), et les amendements AN unitaires des 15e et 16e (unitaires.py, décision du
# 2026-10-27) : à n'interroger qu'un document à la fois, lentement.
OFFICIAL_HOSTS = frozenset(
    {
        "echanges.dila.gouv.fr",
        "data.senat.fr",
        "data.assemblee-nationale.fr",
        "www.senat.fr",
        "www.assemblee-nationale.fr",
    }
)
USER_AGENT = "legidata-archive/0.1 (+https://github.com/mathis-lab/legidata-opendata)"
# Reprises d'un téléchargement coupé (Range), espacées de RESUME_DELAY × n secondes (au plus
# RESUME_MAX_DELAY).
RESUME_ATTEMPTS = 12
RESUME_DELAY = 15.0
RESUME_MAX_DELAY = 300.0
# Reprises d'affilée sans un octet reçu avant de repartir du début (cache du CDN tronqué).
STUCK_LIMIT = 3
# Instantanés : versions gardées en plus de la première de chaque mois.
KEEP_LAST = 7
# Garde-fou du crawl AN : pages HTML visitées au plus.
MAX_PAGES = 300

Status = Literal["new", "unchanged", "present"]


class ArchiveError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Remote:
    """Un fichier distant et son chemin relatif dans l'archive."""

    url: str
    path: PurePosixPath


@dataclass(frozen=True, slots=True)
class Result:
    remote: Remote
    status: Status
    file: Path | None = None


# --- Sources ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DilaFonds:
    """Fonds DILA : listing Apache de dumps globaux et de deltas `.tar.gz`, immuables."""

    url: str  # https://echanges.dila.gouv.fr/OPENDATA/LEGI/
    prefix: str  # dila/legi
    immutable: bool = field(default=True, init=False)

    def remotes(self, client: httpx.Client) -> list[Remote]:
        links = [u for u in page_links(client, self.url) if u.endswith(".tar.gz")]
        if not links:
            raise ArchiveError(f"aucun .tar.gz dans le listing {self.url}")
        return [
            Remote(url=u, path=PurePosixPath(self.prefix, PurePosixPath(urlsplit(u).path).name))
            for u in links
        ]


@dataclass(frozen=True, slots=True)
class SenatDump:
    """Base du Sénat : un zip de script SQL régénéré chaque nuit sous la même URL."""

    url: str  # https://data.senat.fr/data/dosleg/dosleg.zip
    prefix: str  # senat/dosleg
    immutable: bool = field(default=False, init=False)

    def remotes(self, client: httpx.Client) -> list[Remote]:
        return [Remote(url=self.url, path=PurePosixPath(self.prefix))]


# Zips AN : /static/openData/repository/<législature>/<chemin>/<nom>.(xml|json).zip
AN_ZIP = re.compile(r"/static/openData/repository/(\d+)/(.+)\.(xml|json)\.zip$")
# Jeux gardés : dossiers, amendements, scrutins (loi/), acteurs et organes (amo/), réunions.
# Le site lie aussi questions, débats (Syceron) et jeux ad hoc : hors périmètre, ~0,7 Go.
AN_DATASETS = re.compile(r"^(loi|amo|vp/reunions)/")
# Zips d'amendements des 15e et 16e tronqués sur le serveur de l'AN (aucun octet au-delà de
# la coupure, constaté le 2026-10-27) : relancés chaque nuit, ils faisaient échouer le Job
# sans rien apporter. Ces amendements viennent un par un de unitaires.py.
AN_EXCLUS = frozenset(
    {
        ("15", "loi/amendements_legis/Amendements_XV"),
        ("16", "loi/amendements_div_legis/Amendements"),
    }
)


@dataclass(frozen=True, slots=True)
class AnRepository:
    """Open data AN : zips par législature, découverts en parcourant le site.

    Les pages changent d'une législature à l'autre ; plutôt que de figer des URL, on suit
    les liens HTML du site (même hôte) et on garde les zips du dépôt `openData`, au format
    XML de préférence (le JSON en est une traduction mécanique).
    """

    url: str  # https://data.assemblee-nationale.fr/
    prefix: str  # an
    min_legislature: int = 14
    immutable: bool = field(default=False, init=False)

    def remotes(self, client: httpx.Client) -> list[Remote]:
        zips: dict[tuple[str, str], dict[str, str]] = {}
        for url in crawl(client, self.url, MAX_PAGES):
            m = AN_ZIP.search(urlsplit(url).path)
            if (
                m
                and int(m[1]) >= self.min_legislature
                and AN_DATASETS.match(m[2])
                and (m[1], m[2]) not in AN_EXCLUS
            ):
                zips.setdefault((m[1], m[2]), {})[m[3]] = url
        if not zips:
            raise ArchiveError(f"aucun zip openData trouvé depuis {self.url}")
        remotes = []
        for (legislature, stem), formats in sorted(zips.items()):
            fmt = "xml" if "xml" in formats else "json"
            remotes.append(
                Remote(url=formats[fmt], path=PurePosixPath(self.prefix, legislature, stem, fmt))
            )
        return remotes


Archivable = DilaFonds | SenatDump | AnRepository

ARCHIVES: dict[str, Archivable] = {
    "dila-legi": DilaFonds("https://echanges.dila.gouv.fr/OPENDATA/LEGI/", "dila/legi"),
    "dila-jorf": DilaFonds("https://echanges.dila.gouv.fr/OPENDATA/JORF/", "dila/jorf"),
    "dila-dole": DilaFonds("https://echanges.dila.gouv.fr/OPENDATA/DOLE/", "dila/dole"),
    "senat-dosleg": SenatDump("https://data.senat.fr/data/dosleg/dosleg.zip", "senat/dosleg"),
    "senat-ameli": SenatDump("https://data.senat.fr/data/ameli/ameli.zip", "senat/ameli"),
    "an": AnRepository("https://data.assemblee-nationale.fr/", "an"),
}


# --- HTTP -------------------------------------------------------------------------------


def check_host(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in OFFICIAL_HOSTS:
        raise ArchiveError(f"hôte non officiel refusé : {url}")


def _check_request(request: httpx.Request) -> None:
    check_host(str(request.url))


def make_client() -> httpx.Client:
    """Client HTTP : hôtes officiels seuls (redirections comprises), délais larges."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=httpx.Timeout(60.0, read=300.0),
        transport=httpx.HTTPTransport(retries=3),
        event_hooks={"request": [_check_request]},
    )


def https_if_official(url: str) -> str:
    """Le site de l'AN lie certaines pages et certains zips en http:// : même ressource en https."""
    parts = urlsplit(url)
    if parts.scheme == "http" and parts.hostname in OFFICIAL_HOSTS:
        return parts._replace(scheme="https").geturl()
    return url


def page_links(client: httpx.Client, url: str) -> list[str]:
    """Liens absolus d'une page HTML (ou d'un listing Apache), dans l'ordre, sans doublon."""
    response = client.get(url)
    response.raise_for_status()
    doc = lxml.html.fromstring(response.content)
    links: dict[str, None] = {}
    for href in doc.xpath("//a/@href"):
        absolute = urljoin(str(response.url), str(href)).split("#", 1)[0]
        links.setdefault(https_if_official(absolute), None)
    return list(links)


def crawl(client: httpx.Client, start: str, max_pages: int) -> Iterator[str]:
    """Parcourt les pages HTML d'un hôte en largeur et rend chaque lien rencontré."""
    host = urlsplit(start).hostname
    queue, seen = [start], {start}
    visited = 0
    while queue and visited < max_pages:
        page = queue.pop(0)
        visited += 1
        try:
            links = page_links(client, page)
        except (httpx.HTTPError, ArchiveError) as e:
            log.warning("page ignorée %s : %s", page, e)
            continue
        for link in links:
            yield link
            parts = urlsplit(link)
            is_page = not PurePosixPath(parts.path).suffix or parts.path.endswith(".html")
            same_site = parts.scheme == "https" and parts.hostname == host
            if same_site and is_page and link not in seen:
                seen.add(link)
                queue.append(link)
    if queue:
        log.warning("crawl arrêté après %d pages (%d en attente)", max_pages, len(queue))


@dataclass(frozen=True, slots=True)
class Downloaded:
    size: int
    sha256: str
    headers: dict[str, str]


def download(client: httpx.Client, url: str, dest: Path, part: Path | None = None) -> Downloaded:
    """Télécharge `url` vers `dest` de façon atomique (fichier `.part`, fsync, renommage).

    Le CDN de l'AN coupe parfois les gros transferts (constaté sur les zips de 400 à 700 Mo) :
    une coupure reprend là où elle s'est arrêtée (`Range` + `If-Range`), jusqu'à
    `RESUME_ATTEMPTS` fois. Si le fichier a changé entre-temps, le serveur renvoie 200 et le
    téléchargement repart de zéro. Après le dernier essai, le morceau reçu est gardé (`part`,
    avec ses en-têtes dans `<part>.meta`) : le passage suivant le reprend au lieu de repartir
    de zéro.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = part or dest.with_name(dest.name + ".part")
    meta = part.with_name(part.name + ".meta")
    digest = hashlib.sha256()
    size = 0
    total: int | None = None
    headers: dict[str, str] = {}
    if part.exists() and meta.exists():
        saved = json.loads(meta.read_text(encoding="utf-8"))
        if saved.get("url") == url:
            headers, total = saved["headers"], saved.get("total")
            with part.open("rb") as previous:
                while chunk := previous.read(1 << 20):
                    digest.update(chunk)
                    size += len(chunk)
            log.info("%s : reprise du passage précédent à %d octets", url, size)
    keep = False
    try:
        with part.open("r+b" if size else "wb") as out:
            out.seek(size)
            stuck = 0  # reprises d'affilée sans un octet reçu
            for attempt in range(RESUME_ATTEMPTS + 1):
                request_headers = {}
                validator = headers.get("etag") or headers.get("last-modified")
                if stuck >= STUCK_LIMIT:
                    # Le CDN de l'AN répond 206 puis rien, toujours au même octet (copie en
                    # cache tronquée ?) : on repart du début en lui demandant de revalider.
                    log.warning("%s bloqué à %d octets, nouveau départ", url, size)
                    request_headers = {"Cache-Control": "no-cache", "Pragma": "no-cache"}
                    stuck = 0
                elif size and validator:
                    request_headers = {"Range": f"bytes={size}-", "If-Range": validator}
                before = size
                try:
                    with client.stream("GET", url, headers=request_headers) as response:
                        response.raise_for_status()
                        if response.status_code != 206:  # premier essai, ou reprise refusée
                            out.seek(0)
                            out.truncate()
                            digest, size = hashlib.sha256(), 0
                            headers = {
                                k: response.headers[k]
                                for k in ("etag", "last-modified", "content-length")
                                if k in response.headers
                            }
                            identity = "content-encoding" not in response.headers
                            length = response.headers.get("content-length")
                            total = int(length) if length is not None and identity else None
                            meta.write_text(
                                json.dumps({"url": url, "headers": headers, "total": total}),
                                encoding="utf-8",
                            )
                        # Sans taille de bloc : chaque morceau reçu est écrit, rien n'est
                        # perdu dans un tampon si la connexion coupe.
                        for chunk in response.iter_bytes():
                            out.write(chunk)
                            digest.update(chunk)
                            size += len(chunk)
                    break
                except (httpx.TransportError, httpx.DecodingError, httpx.HTTPStatusError) as e:
                    # Un 5xx (503 du CDN entre deux coupures) se retente comme une coupure ;
                    # un 4xx non : le morceau gardé ne servirait à rien.
                    retryable = (
                        not isinstance(e, httpx.HTTPStatusError) or e.response.status_code >= 500
                    )
                    if not retryable or attempt == RESUME_ATTEMPTS:
                        out.flush()
                        os.fsync(out.fileno())
                        validator = headers.get("etag") or headers.get("last-modified")
                        keep = retryable and bool(size and validator)
                        raise
                    stuck = stuck + 1 if size == before and before else 0
                    log.warning("%s coupé à %d octets (%s), reprise", url, size, e)
                    time.sleep(min(RESUME_DELAY * (attempt + 1), RESUME_MAX_DELAY))
            out.flush()
            os.fsync(out.fileno())
        if total is not None and total != size:
            raise ArchiveError(f"{url} : {size} octets reçus sur {total}")
        part.replace(dest)
        fsync_dir(dest.parent)
    finally:
        if keep:
            log.warning("%s : %d octets gardés pour le prochain passage", url, size)
        else:
            part.unlink(missing_ok=True)
            meta.unlink(missing_ok=True)
    return Downloaded(size=size, sha256=digest.hexdigest(), headers=headers)


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# --- Archive ----------------------------------------------------------------------------


def sidecar(file: Path) -> Path:
    return file.with_name(file.name + ".json")


def write_sidecar(file: Path, url: str, got: Downloaded, now: datetime) -> None:
    meta = {
        "url": url,
        "archived_at": now.isoformat(),
        "size": got.size,
        "sha256": got.sha256,
        "headers": got.headers,
    }
    sidecar(file).write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_sidecar(file: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads(sidecar(file).read_text(encoding="utf-8"))
    return data


def archive_immutable(client: httpx.Client, remote: Remote, root: Path, now: datetime) -> Result:
    dest = root / remote.path
    if dest.exists():
        return Result(remote, "present", dest)
    got = download(client, remote.url, dest)
    write_sidecar(dest, remote.url, got, now)
    log.info("nouveau %s (%d octets)", remote.path, got.size)
    return Result(remote, "new", dest)


def versions(directory: Path) -> list[Path]:
    """Versions d'un instantané, de la plus ancienne à la plus récente (nom = horodatage)."""
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and sidecar(p).exists())


def unchanged_upstream(client: httpx.Client, url: str, last: Path) -> bool:
    """HEAD : mêmes ETag / Last-Modified + taille que la dernière version → rien à faire."""
    previous = read_sidecar(last).get("headers")
    if not isinstance(previous, dict):
        return False
    response = client.head(url)
    if response.status_code != 200:
        return False
    keys = [k for k in ("etag", "last-modified") if k in previous]
    return bool(keys) and all(
        response.headers.get(k) == previous.get(k) for k in [*keys, "content-length"]
    )


def archive_snapshot(client: httpx.Client, remote: Remote, root: Path, now: datetime) -> Result:
    directory = root / remote.path
    existing = versions(directory)
    if existing and unchanged_upstream(client, remote.url, existing[-1]):
        return Result(remote, "unchanged", existing[-1])
    suffix = "".join(PurePosixPath(urlsplit(remote.url).path).suffixes[-2:]) or ".bin"
    dest = directory / f"{now:%Y%m%dT%H%M%SZ}{suffix}"
    # Morceau d'un passage précédent coupé : nom fixe (pas d'horodatage) pour être repris.
    got = download(client, remote.url, dest, part=directory / f"en-cours{suffix}.part")
    if existing and read_sidecar(existing[-1]).get("sha256") == got.sha256:
        # Contenu identique : on garde l'ancienne version, mais avec les en-têtes à jour
        # pour que le prochain HEAD suffise.
        dest.unlink()
        last = existing[-1]
        meta = read_sidecar(last)
        meta["headers"] = got.headers
        sidecar(last).write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", "utf-8")
        return Result(remote, "unchanged", last)
    write_sidecar(dest, remote.url, got, now)
    log.info("nouvelle version %s (%d octets)", dest.relative_to(root), got.size)
    prune(versions(directory))
    return Result(remote, "new", dest)


def to_prune(files: list[Path], keep_last: int = KEEP_LAST) -> list[Path]:
    """Versions à supprimer : ni parmi les `keep_last` dernières, ni première de son mois."""
    keep = set(files[-keep_last:])
    months: set[str] = set()
    for f in files:  # ordre chronologique : la première vue d'un mois est gardée
        month = f.name[:6]  # AAAAMM
        if month not in months:
            months.add(month)
            keep.add(f)
    return [f for f in files if f not in keep]


def prune(files: list[Path]) -> None:
    for f in to_prune(files):
        log.info("élagage %s", f)
        f.unlink()
        sidecar(f).unlink(missing_ok=True)


def archive_source(
    name: str, root: Path, client: httpx.Client, now: datetime | None = None
) -> list[Result]:
    """Archive une source ; lève ArchiveError si un fichier n'a pas pu être archivé."""
    spec = ARCHIVES[name]
    now = now or datetime.now(UTC)
    results: list[Result] = []
    failures: list[str] = []
    try:
        remotes = spec.remotes(client)
    except (httpx.HTTPError, ArchiveError) as e:
        raise ArchiveError(f"{name} : liste des fichiers illisible ({e})") from e
    for remote in remotes:
        try:
            check_host(remote.url)
            if ".." in remote.path.parts or remote.path.is_absolute():
                raise ArchiveError(f"chemin d'archive refusé : {remote.path}")
            if spec.immutable:
                results.append(archive_immutable(client, remote, root, now))
            else:
                results.append(archive_snapshot(client, remote, root, now))
        except (httpx.HTTPError, ArchiveError, OSError) as e:
            log.error("échec %s : %s", remote.url, e)
            failures.append(remote.url)
    if failures:
        raise ArchiveError(f"{name} : {len(failures)} fichier(s) non archivé(s)")
    return results


def summarize(results: Iterable[Result]) -> dict[str, int]:
    counts = {"new": 0, "unchanged": 0, "present": 0}
    for r in results:
        counts[r.status] += 1
    return counts
