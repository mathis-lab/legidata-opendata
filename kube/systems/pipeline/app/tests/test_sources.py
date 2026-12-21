from legidata.sources import SOURCES

OFFICIAL_HOSTS = (
    "https://data.senat.fr/",
    "https://data.assemblee-nationale.fr/",
    "https://echanges.dila.gouv.fr/",
    "https://www.senat.fr/",
    "https://www.assemblee-nationale.fr/",
)


def test_only_official_publishers() -> None:
    for source in SOURCES:
        assert source.url.startswith(OFFICIAL_HOSTS), source.name


def test_names_are_unique() -> None:
    names = [s.name for s in SOURCES]
    assert len(names) == len(set(names))


def test_raw_schemas_are_known() -> None:
    assert {s.raw_schema for s in SOURCES} <= {"raw_an", "raw_senat", "raw_dila", "raw_textes"}
