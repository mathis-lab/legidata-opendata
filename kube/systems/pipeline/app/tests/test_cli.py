from typer.testing import CliRunner

from legidata.cli import app
from legidata.sources import SOURCES

runner = CliRunner()


def test_sources_lists_every_official_source() -> None:
    result = runner.invoke(app, ["sources"])
    assert result.exit_code == 0
    for source in SOURCES:
        assert source.name in result.output


def test_ingest_rejects_unknown_source() -> None:
    result = runner.invoke(app, ["ingest", "tricoteuses"])
    assert result.exit_code != 0


def test_archive_rejects_unknown_source() -> None:
    result = runner.invoke(app, ["archive", "tricoteuses"])
    assert result.exit_code != 0


def test_ingest_rejects_unknown_mode() -> None:
    result = runner.invoke(app, ["ingest", "an", "--mode", "partiel"])
    assert result.exit_code != 0
