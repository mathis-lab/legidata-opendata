"""Registre des sources officielles. Aucune source tierce (republication) n'est admise."""

from dataclasses import dataclass
from enum import StrEnum


class World(StrEnum):
    PARLEMENT = "parlement"
    PONT = "pont"
    PROMULGUE = "promulgue"
    CONSOLIDE = "consolide"


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    world: World
    publisher: str
    url: str
    format: str
    content: str
    # Le schéma Postgres où la source est chargée telle que publiée.
    raw_schema: str


SOURCES: tuple[Source, ...] = (
    Source(
        name="senat-dosleg",
        world=World.PARLEMENT,
        publisher="Sénat",
        url="https://data.senat.fr/",
        format="dump PostgreSQL",
        content="textes déposés au Sénat, dossiers législatifs",
        raw_schema="raw_senat",
    ),
    Source(
        name="senat-ameli",
        world=World.PARLEMENT,
        publisher="Sénat",
        url="https://data.senat.fr/",
        format="dump PostgreSQL",
        content="amendements de séance et de commission, avec leur sort",
        raw_schema="raw_senat",
    ),
    Source(
        name="an",
        world=World.PARLEMENT,
        publisher="Assemblée nationale",
        url="https://data.assemblee-nationale.fr/",
        format="JSON / XML zippés",
        content="dossiers, amendements, scrutins, acteurs, organes",
        raw_schema="raw_an",
    ),
    Source(
        name="an-unitaires",
        world=World.PARLEMENT,
        publisher="Assemblée nationale",
        url="https://www.assemblee-nationale.fr/dyn/opendata/",
        format="XML, un fichier par amendement",
        content="amendements des 15e et 16e législatures (zips de l'open data tronqués)",
        raw_schema="raw_an",
    ),
    Source(
        name="textes-an",
        world=World.PARLEMENT,
        publisher="Assemblée nationale",
        url="https://www.assemblee-nationale.fr/",
        format="pages HTML",
        content="texte des projets et propositions de loi à l'AN, découpé en blocs",
        raw_schema="raw_textes",
    ),
    Source(
        name="textes-senat",
        world=World.PARLEMENT,
        publisher="Sénat",
        url="https://www.senat.fr/",
        format="pages HTML",
        content="texte des projets et propositions de loi au Sénat, découpé en blocs",
        raw_schema="raw_textes",
    ),
    Source(
        name="dila-dole",
        world=World.PONT,
        publisher="DILA",
        url="https://echanges.dila.gouv.fr/OPENDATA/DOLE/",
        format="XML (tar.gz)",
        content="dossiers législatifs des lois publiées",
        raw_schema="raw_dila",
    ),
    Source(
        name="dila-jorf",
        world=World.PROMULGUE,
        publisher="DILA",
        url="https://echanges.dila.gouv.fr/OPENDATA/JORF/",
        format="XML (tar.gz), dump + deltas",
        content="textes publiés au Journal officiel",
        raw_schema="raw_dila",
    ),
    Source(
        name="dila-legi",
        world=World.CONSOLIDE,
        publisher="DILA",
        url="https://echanges.dila.gouv.fr/OPENDATA/LEGI/",
        format="XML (tar.gz), dump + deltas",
        content="versions de chaque article, codes et lois",
        raw_schema="raw_dila",
    ),
)


def get_source(name: str) -> Source:
    for source in SOURCES:
        if source.name == name:
            return source
    raise KeyError(name)
