"""Mesure du rejeu en chaîne (étape 0 du « git de la loi »).

Pour chaque segment base → cible (ex. texte déposé → texte de la commission) : les alinéas de
la cible retrouvés à l'identique, et la ressemblance mot à mot du texte entier, d'abord avec la
base seule, puis après rejeu des amendements adoptés. « Écart comblé » = la part de la
différence base → cible que le rejeu fait disparaître.

    python -m legidata_api.mesure_rejeu mesures/etape0-segments.tsv   # lit marts (libpq)
    python -m legidata_api.mesure_rejeu - < segments.tsv                # segments sur stdin
    python -m legidata_api.mesure_rejeu --json segment.json             # segment exporté

Une ligne de segments.tsv : « assemblée<TAB>texte de base<TAB>texte cible[<TAB>organes] »,
`organes` étant une regex sur `organe_examen` (« commission » au Sénat, « ^CION » à l'AN).
"""

import argparse
import json
import statistics
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from legidata_api.rejeu import Amendement, Rejeu, concordance, rejouer, similarite


@dataclass
class Segment:
    nom: str
    base: dict[str, list[tuple[int, str]]]
    cible: list[str]
    amendements: list[Amendement]


@dataclass
class Mesure:
    segment: str
    alineas_cible: int
    amendements: int
    identiques_base: float
    identiques_rejeu: float
    sim_base: float
    sim_rejeu: float
    statuts: Counter[str]

    @property
    def ecart_comble(self) -> float:
        """Part de l'écart base → cible que le rejeu fait disparaître (mot à mot)."""
        if self.sim_base >= 1:
            return 1.0
        return (self.sim_rejeu - self.sim_base) / (1 - self.sim_base)


def depuis_json(nom: str, j: dict[str, Any]) -> Segment:
    """Format : {"base": [[article, alinéa, texte]…], "cible": [texte…],
    "amdts": [[id, division, alinéa, position, dispositif, ordre, numéro]…]}."""
    base: dict[str, list[tuple[int, str]]] = {}
    for article, alinea, texte in j["base"]:
        base.setdefault(article, []).append((alinea, texte))
    amdts = [Amendement(*a) for a in j["amdts"] or []]
    return Segment(nom, base, j["cible"], amdts)


SQL_SEGMENT = """
SELECT json_build_object(
  'base', (SELECT json_agg(json_build_array(article, alinea, texte) ORDER BY article_ordre, alinea)
           FROM marts.alinea WHERE assemblee = %(assemblee)s AND texte_cle = %(base)s),
  'cible', (SELECT json_agg(texte ORDER BY article_ordre, alinea)
            FROM marts.alinea WHERE assemblee = %(assemblee)s AND texte_cle = %(cible)s),
  'amdts', (SELECT json_agg(json_build_array(amendement_id, division, alinea, position,
                                             dispositif, ordre, numero))
            FROM marts.amendement
            WHERE assemblee = %(assemblee)s AND texte_cle = %(base)s AND sort ~* '^adopt'
              AND coalesce(organe_examen, '') ~ %(organes)s)
) AS j
"""


def lire_segments(lignes: Iterable[str]) -> Iterator[tuple[str, str, str, str]]:
    for ligne in lignes:
        if not ligne.strip() or ligne.startswith("#"):
            continue
        champs = ligne.rstrip("\n").split("\t")
        yield champs[0], champs[1], champs[2], champs[3] if len(champs) > 3 else ""


def depuis_base(dsn: str, segments: Iterable[tuple[str, str, str, str]]) -> Iterator[Segment]:
    import psycopg

    with psycopg.connect(dsn) as conn:
        for assemblee, base, cible, organes in segments:
            params = {"assemblee": assemblee, "base": base, "cible": cible, "organes": organes}
            row = conn.execute(SQL_SEGMENT, params).fetchone()
            if row is None or not row[0]["base"] or not row[0]["cible"]:
                print(f"{assemblee} {base} → {cible} : texte absent, ignoré", file=sys.stderr)
                continue
            yield depuis_json(f"{assemblee} {base} → {cible}", row[0])


def mesurer(seg: Segment) -> tuple[Mesure, Rejeu]:
    rejeu = rejouer(seg.base, seg.amendements)
    base = [t for alineas in seg.base.values() for _, t in alineas]
    mesure = Mesure(
        segment=seg.nom,
        alineas_cible=len(seg.cible),
        amendements=len(seg.amendements),
        identiques_base=concordance(base, seg.cible),
        identiques_rejeu=concordance(rejeu.alineas(), seg.cible),
        sim_base=similarite(base, seg.cible),
        sim_rejeu=similarite(rejeu.alineas(), seg.cible),
        statuts=Counter(c.statut for c in rejeu.commits),
    )
    return mesure, rejeu


def _json(chemin: str) -> dict[str, Any]:
    with open(chemin, encoding="utf-8") as f:
        return dict(json.load(f))


def _lignes(chemin: str) -> list[str]:
    if chemin == "-":
        return sys.stdin.readlines()
    with open(chemin, encoding="utf-8") as f:
        return f.readlines()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("fichiers", nargs="+", help="segments.tsv (- = stdin), ou JSON avec --json")
    p.add_argument("--json", action="store_true", help="les fichiers sont des segments exportés")
    p.add_argument("-v", "--detail", action="store_true", help="statut de chaque commit")
    args = p.parse_args(argv)

    segments: Iterable[Segment]
    if args.json:
        segments = (depuis_json(f, _json(f)) for f in args.fichiers)
    else:
        from legidata_api.config import get_settings

        lignes = [ligne for f in args.fichiers for ligne in _lignes(f)]
        segments = depuis_base(get_settings().database_url, lire_segments(lignes))

    print(
        "segment\talinéas cible\tamendements adoptés\talinéas identiques base\trejeu"
        "\tressemblance base\trejeu\técart comblé\tstatuts"
    )
    mesures: list[Mesure] = []
    for seg in segments:
        m, rejeu = mesurer(seg)
        mesures.append(m)
        statuts = ", ".join(f"{k} {v}" for k, v in m.statuts.most_common())
        print(
            f"{m.segment}\t{m.alineas_cible}\t{m.amendements}\t"
            f"{m.identiques_base:.0%}\t{m.identiques_rejeu:.0%}\t{m.sim_base:.0%}\t"
            f"{m.sim_rejeu:.0%}\t{m.ecart_comble:.0%}\t{statuts}",
            flush=True,
        )
        if args.detail:
            for c in rejeu.commits:
                faites = f"{c.appliquees}/{c.appliquees + c.non_appliquees}"
                print(f"  {','.join(c.amendement_ids)}\t{c.article}\t{c.statut}\t{faites}")
    if mesures:
        total: Counter[str] = sum((m.statuts for m in mesures), Counter())
        print(
            f"# {len(mesures)} segments — médianes : ressemblance base "
            f"{statistics.median(m.sim_base for m in mesures):.0%}, rejeu "
            f"{statistics.median(m.sim_rejeu for m in mesures):.0%}, écart comblé "
            f"{statistics.median(m.ecart_comble for m in mesures):.0%} — commits : "
            + ", ".join(f"{k} {v}" for k, v in total.most_common())
        )


if __name__ == "__main__":
    main()
