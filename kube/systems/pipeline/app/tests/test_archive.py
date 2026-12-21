import hashlib
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import httpx
import pytest

from legidata import archive, pages, unitaires
from legidata.archive import (
    ARCHIVES,
    OFFICIAL_HOSTS,
    ArchiveError,
    archive_source,
    read_sidecar,
    to_prune,
    versions,
)
from legidata.sources import SOURCES

DILA = "https://echanges.dila.gouv.fr/OPENDATA/LEGI/"
LISTING = """<html><body><h1>Index of /OPENDATA/LEGI</h1><pre>
<a href="?C=N;O=D">Name</a> <a href="/OPENDATA/">Parent Directory</a>
<a href="Freemium_legi_global_20250713-140000.tar.gz">Freemium_legi_global_2025…</a>
<a href="LEGI_20251023-210512.tar.gz">LEGI_20251023-210512.tar.gz</a>
<a href="LEGI_20251024-211003.tar.gz">LEGI_20251024-211003.tar.gz</a>
</pre></body></html>"""

T1 = datetime(2026, 10, 24, 23, 0, tzinfo=UTC)
T2 = datetime(2026, 10, 25, 23, 0, tzinfo=UTC)


class FakeServer:
    """Serveur en mémoire : chemins → contenu, avec compteur de GET et ETag = sha256."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.gets: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url not in self.files:
            return httpx.Response(404)
        body = self.files[url]
        headers = {
            "etag": hashlib.sha256(body).hexdigest()[:16],
            "content-length": str(len(body)),
        }
        if request.method == "HEAD":
            return httpx.Response(200, headers=headers)
        self.gets.append(url)
        return httpx.Response(200, headers=headers, content=body)

    def client(self) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(self),
            event_hooks={"request": [archive._check_request]},
            follow_redirects=True,
        )


def test_archives_cover_every_source() -> None:
    # Textes et amendements AN unitaires ont leur propre archivage, lent (`archive-textes`,
    # `archive-unitaires`).
    names = set(ARCHIVES) | set(pages.SOURCES) | {unitaires.SOURCE}
    assert names == {s.name for s in SOURCES}


def test_archive_urls_are_official() -> None:
    for spec in ARCHIVES.values():
        archive.check_host(spec.url)
    assert {s.url.split("/")[2] for s in SOURCES} <= OFFICIAL_HOSTS


def test_dila_downloads_new_files_once(tmp_path: Path) -> None:
    server = FakeServer(
        {
            DILA: LISTING.encode(),
            DILA + "Freemium_legi_global_20250713-140000.tar.gz": b"global",
            DILA + "LEGI_20251023-210512.tar.gz": b"delta1",
            DILA + "LEGI_20251024-211003.tar.gz": b"delta2",
        }
    )
    with server.client() as client:
        first = archive_source("dila-legi", tmp_path, client, T1)
        assert [r.status for r in first] == ["new"] * 3
        second = archive_source("dila-legi", tmp_path, client, T2)
        assert [r.status for r in second] == ["present"] * 3
    delta = tmp_path / "dila/legi/LEGI_20251024-211003.tar.gz"
    assert delta.read_bytes() == b"delta2"
    assert read_sidecar(delta)["sha256"] == hashlib.sha256(b"delta2").hexdigest()
    assert len(server.gets) == 1 + 3 + 1  # listing, 3 fichiers, listing
    assert not list(tmp_path.rglob("*.part"))


def test_dila_never_deletes_files_gone_upstream(tmp_path: Path) -> None:
    old = tmp_path / "dila/legi/LEGI_20240101-210000.tar.gz"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"vieux delta")
    server = FakeServer({DILA: LISTING.encode()})
    server.files.update(
        {
            DILA + "Freemium_legi_global_20250713-140000.tar.gz": b"g",
            DILA + "LEGI_20251023-210512.tar.gz": b"d1",
            DILA + "LEGI_20251024-211003.tar.gz": b"d2",
        }
    )
    with server.client() as client:
        archive_source("dila-legi", tmp_path, client, T1)
    assert old.read_bytes() == b"vieux delta"


def test_empty_listing_is_an_error(tmp_path: Path) -> None:
    server = FakeServer({DILA: b"<html><body>maintenance</body></html>"})
    with server.client() as client, pytest.raises(ArchiveError):
        archive_source("dila-legi", tmp_path, client, T1)


def test_failed_download_leaves_no_file(tmp_path: Path) -> None:
    server = FakeServer({DILA: LISTING.encode()})  # fichiers absents → 404
    with server.client() as client, pytest.raises(ArchiveError):
        archive_source("dila-legi", tmp_path, client, T1)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_snapshot_keeps_a_version_only_when_content_changes(tmp_path: Path) -> None:
    url = ARCHIVES["senat-dosleg"].url
    server = FakeServer({url: b"dump v1"})
    directory = tmp_path / "senat/dosleg"
    with server.client() as client:
        assert archive_source("senat-dosleg", tmp_path, client, T1)[0].status == "new"
        # Même ETag : le HEAD suffit, pas de GET
        assert archive_source("senat-dosleg", tmp_path, client, T2)[0].status == "unchanged"
        assert server.gets == [url]
        server.files[url] = b"dump v2"
        later = datetime(2026, 10, 26, 23, 0, tzinfo=UTC)
        assert archive_source("senat-dosleg", tmp_path, client, later)[0].status == "new"
    assert [p.name for p in versions(directory)] == ["20261024T230000Z.zip", "20261026T230000Z.zip"]


def test_snapshot_same_content_new_etag_is_unchanged(tmp_path: Path) -> None:
    url = ARCHIVES["senat-ameli"].url
    server = FakeServer({url: b"ameli"})
    with server.client() as client:
        archive_source("senat-ameli", tmp_path, client, T1)
        # Régénéré à l'identique mais ETag différent : téléchargé, comparé, pas gardé
        (only,) = versions(tmp_path / "senat/ameli")
        meta = read_sidecar(only)
        meta["headers"] = {"etag": "autre", "content-length": "5"}
        archive.sidecar(only).write_text(archive.json.dumps(meta))
        assert archive_source("senat-ameli", tmp_path, client, T2)[0].status == "unchanged"
    assert len(versions(tmp_path / "senat/ameli")) == 1


def test_prune_keeps_last_versions_and_first_of_each_month() -> None:
    names = [f"202609{d:02d}T230000Z.zip" for d in range(1, 31)] + [
        f"202610{d:02d}T230000Z.zip" for d in range(1, 21)
    ]
    files = [Path(n) for n in names]
    pruned = {p.name for p in to_prune(files, keep_last=7)}
    kept = [p.name for p in files if p.name not in pruned]
    assert kept == [
        "20260901T230000Z.zip",
        "20261001T230000Z.zip",
        *[f"202610{d:02d}T230000Z.zip" for d in range(14, 21)],
    ]


AN = "https://data.assemblee-nationale.fr/"
REPO = AN + "static/openData/repository/"


def test_an_crawls_site_and_prefers_xml(tmp_path: Path) -> None:
    server = FakeServer(
        {
            AN: b'<a href="/travaux-parlementaires/votes">votes</a><a href="https://x.org/">x</a>',
            AN + "travaux-parlementaires/votes": (
                b'<a href="/static/openData/repository/17/loi/scrutins/Scrutins.json.zip">j</a>'
                b'<a href="/static/openData/repository/17/loi/scrutins/Scrutins.xml.zip">x</a>'
                b'<a href="/static/openData/repository/16/loi/scrutins/Scrutins.json.zip">j</a>'
                b'<a href="/static/openData/repository/13/loi/scrutins/Scrutins.xml.zip">x</a>'
            ),
            REPO + "17/loi/scrutins/Scrutins.xml.zip": b"xml17",
            REPO + "16/loi/scrutins/Scrutins.json.zip": b"json16",
        }
    )
    with server.client() as client:
        results = archive_source("an", tmp_path, client, T1)
    paths = sorted(str(r.remote.path) for r in results)
    assert paths == ["an/16/loi/scrutins/Scrutins/json", "an/17/loi/scrutins/Scrutins/xml"]
    (v17,) = versions(tmp_path / "an/17/loi/scrutins/Scrutins/xml")
    assert v17.name == "20261024T230000Z.xml.zip"
    assert "https://x.org/" not in server.gets  # jamais d'hôte non officiel


def test_redirect_to_unofficial_host_is_refused(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://cdn.example.com/dosleg.zip"})

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        event_hooks={"request": [archive._check_request]},
        follow_redirects=True,
    )
    with client, pytest.raises(ArchiveError):
        archive_source("senat-dosleg", tmp_path, client, T1)
    assert not (tmp_path / "senat").exists() or not versions(tmp_path / "senat/dosleg")


def test_remote_paths_stay_inside_archive() -> None:
    for spec in ARCHIVES.values():
        assert not PurePosixPath(spec.prefix).is_absolute()
        assert ".." not in PurePosixPath(spec.prefix).parts


def test_an_follows_http_links_as_https_and_keeps_core_datasets(tmp_path: Path) -> None:
    # Le site lie certaines pages et certains zips en http:// absolu (constaté le 24/10).
    server = FakeServer(
        {
            AN: b'<a href="http://data.assemblee-nationale.fr/archives-15e">15e</a>',
            AN + "archives-15e": (
                b'<a href="http://data.assemblee-nationale.fr/static/openData/repository/15/loi/'
                b'dossiers_legislatifs/Dossiers_Legislatifs_XV.xml.zip">d</a>'
                b'<a href="/static/openData/repository/15/loi/amendements_legis/'
                b'Amendements_XV.xml.zip">a</a>'  # tronqué sur le serveur : exclu
                b'<a href="/static/openData/repository/15/questions/questions_ecrites/'
                b'Questions_ecrites_XV.xml.zip">q</a>'
                b'<a href="/static/openData/repository/15/vp/syceronbrut/syseron.xml.zip">s</a>'
                b'<a href="/static/openData/repository/15/vp/reunions/Agenda_XV.xml.zip">r</a>'
            ),
            REPO + "15/loi/dossiers_legislatifs/Dossiers_Legislatifs_XV.xml.zip": b"dos",
            REPO + "15/vp/reunions/Agenda_XV.xml.zip": b"agenda",
        }
    )
    with server.client() as client:
        results = archive_source("an", tmp_path, client, T1)
    assert sorted(str(r.remote.path) for r in results) == [
        "an/15/loi/dossiers_legislatifs/Dossiers_Legislatifs_XV/xml",
        "an/15/vp/reunions/Agenda_XV/xml",
    ]
    assert all(r.remote.url.startswith("https://") for r in results)


def test_an_page_error_is_skipped(tmp_path: Path) -> None:
    server = FakeServer(
        {
            AN: (
                b'<a href="/archives-14e/agendas">500</a>'
                b'<a href="/static/openData/repository/17/loi/scrutins/Scrutins.xml.zip">x</a>'
            ),
            REPO + "17/loi/scrutins/Scrutins.xml.zip": b"xml17",
        }
    )
    with server.client() as client:
        results = archive_source("an", tmp_path, client, T1)
    assert [r.status for r in results] == ["new"]


class CutStream(httpx.SyncByteStream):
    """Corps qui s'interrompt après `cut` octets, comme le CDN de l'AN sur les gros zips."""

    def __init__(self, body: bytes, cut: int) -> None:
        self.body, self.cut = body, cut

    def __iter__(self):  # type: ignore[no-untyped-def]
        yield self.body[: self.cut]
        raise httpx.RemoteProtocolError("peer closed connection")


def test_download_resumes_after_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    body = bytes(range(256)) * 400
    ranges: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        ranges.append(request.headers.get("range"))
        headers = {"etag": '"v1"', "content-length": str(len(body))}
        if len(ranges) == 1:
            return httpx.Response(200, headers=headers, stream=CutStream(body, 1000))
        start = int(request.headers["range"].removeprefix("bytes=").rstrip("-"))
        assert request.headers["if-range"] == '"v1"'
        part = body[start:]
        return httpx.Response(
            206,
            headers={"etag": '"v1"', "content-length": str(len(part))},
            content=part,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        got = archive.download(client, "https://data.assemblee-nationale.fr/x.zip", tmp_path / "x")
    assert ranges == [None, "bytes=1000-"]
    assert (tmp_path / "x").read_bytes() == body
    assert got.sha256 == hashlib.sha256(body).hexdigest()
    assert got.headers["content-length"] == str(len(body))


def test_download_restarts_when_file_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                headers={"etag": '"v1"', "content-length": "10"},
                stream=CutStream(b"a" * 10, 4),
            )
        # If-Range ne correspond plus : fichier entier, nouvelle version
        return httpx.Response(200, headers={"etag": '"v2"'}, content=b"nouveau")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        got = archive.download(client, "https://data.senat.fr/x.zip", tmp_path / "x")
    assert (tmp_path / "x").read_bytes() == b"nouveau"
    assert got.headers["etag"] == '"v2"'


def test_download_keeps_part_for_next_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    monkeypatch.setattr(archive, "RESUME_ATTEMPTS", 1)
    body = bytes(range(256)) * 40
    url = "https://data.assemblee-nationale.fr/x.zip"
    ranges: list[str | None] = []
    serve_all = False

    def handler(request: httpx.Request) -> httpx.Response:
        ranges.append(request.headers.get("range"))
        start = int(request.headers.get("range", "bytes=0-").removeprefix("bytes=").rstrip("-"))
        status = 206 if start else 200
        rest = body[start:]
        headers = {"etag": '"v1"', "content-length": str(len(rest))}
        if serve_all:
            return httpx.Response(status, headers=headers, content=rest)
        return httpx.Response(status, headers=headers, stream=CutStream(rest, 1000))

    part = tmp_path / "en-cours.zip.part"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.TransportError):
            archive.download(client, url, tmp_path / "v1.zip", part=part)
        assert part.stat().st_size == 2000  # 1er essai + 1 reprise, gardés
        serve_all = True
        got = archive.download(client, url, tmp_path / "v2.zip", part=part)
    assert ranges == [None, "bytes=1000-", "bytes=2000-"]
    assert (tmp_path / "v2.zip").read_bytes() == body
    assert got.sha256 == hashlib.sha256(body).hexdigest()
    assert not part.exists() and not part.with_name(part.name + ".meta").exists()


def test_download_without_validator_drops_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    monkeypatch.setattr(archive, "RESUME_ATTEMPTS", 0)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-length": "10"}, stream=CutStream(b"a" * 10, 4))

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(httpx.TransportError),
    ):
        archive.download(client, "https://data.senat.fr/x.zip", tmp_path / "x")
    assert list(tmp_path.iterdir()) == []


def test_download_keeps_part_after_server_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    monkeypatch.setattr(archive, "RESUME_ATTEMPTS", 1)
    body = b"b" * 3000
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            headers = {"etag": '"v1"', "content-length": str(len(body))}
            return httpx.Response(200, headers=headers, stream=CutStream(body, 1000))
        return httpx.Response(503)

    part = tmp_path / "x.part"
    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        archive.download(client, "https://data.assemblee-nationale.fr/x.zip", tmp_path / "x", part)
    assert calls == 2
    assert part.stat().st_size == 1000


def test_download_restarts_when_resume_is_stuck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(archive, "RESUME_DELAY", 0)
    body = b"c" * 5000
    seen: list[tuple[str | None, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.headers.get("range"), request.headers.get("cache-control")))
        headers = {"etag": '"v1"', "content-length": str(len(body))}
        if request.headers.get("cache-control") == "no-cache":
            return httpx.Response(200, headers=headers, content=body)
        if request.headers.get("range"):  # reprise : 206 puis rien
            return httpx.Response(206, headers={"etag": '"v1"'}, stream=CutStream(b"", 0))
        return httpx.Response(200, headers=headers, stream=CutStream(body, 1000))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        got = archive.download(client, "https://data.assemblee-nationale.fr/x.zip", tmp_path / "x")
    assert seen == [
        (None, None),
        ("bytes=1000-", None),
        ("bytes=1000-", None),
        ("bytes=1000-", None),
        (None, "no-cache"),
    ]
    assert (tmp_path / "x").read_bytes() == body
    assert got.size == len(body)
