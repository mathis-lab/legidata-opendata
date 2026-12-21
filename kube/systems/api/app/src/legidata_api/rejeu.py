"""Rejeu en chaîne des amendements adoptés sur un texte, et concordance avec le texte suivant.

Un segment va d'un texte publié (la base, que citent les amendements) au texte publié suivant
(la cible : texte de commission, texte adopté). On applique les amendements adoptés dans
l'ordre de discussion, chacun sur le résultat du précédent, puis on compte les alinéas de la
cible retrouvés à l'identique. La même mesure sur la base seule dit ce que le rejeu apporte.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Literal

from legidata_api.dispositif import operations, texte_brut
from legidata_api.texte import Article, norme

Statut = Literal["appliqué", "partiel", "non appliqué", "non structuré", "article absent"]

_ADDITIONNEL = re.compile(r"^\s*(?:après|avant)\s+l['’]article\b", re.IGNORECASE)


@dataclass
class Amendement:
    amendement_id: str
    division: str | None
    alinea: int | None
    position: str | None  # AN : « après » / « avant » pour un article additionnel
    dispositif: str | None
    ordre: int | None
    numero: str | None = None


@dataclass
class Commit:
    amendement_ids: list[str]  # amendements identiques adoptés ensemble : un seul commit
    article: str
    statut: Statut
    appliquees: int = 0
    non_appliquees: int = 0


@dataclass
class Rejeu:
    articles: dict[str, Article]
    additionnels: dict[str, list[str]]  # clé add:<amendement> → alinéas du nouvel article
    commits: list[Commit] = field(default_factory=list)

    def alineas(self) -> list[str]:
        sortie = [t for a in self.articles.values() for t in a.alineas()]
        return sortie + [t for alineas in self.additionnels.values() for t in alineas]


def _cle_tri(amdt: Amendement, rang: dict[str, int]) -> tuple[int, int, int, str]:
    article = rang.get(amdt.division or "", len(rang))
    return (
        article,
        amdt.alinea or 0,
        amdt.ordre if amdt.ordre is not None else 2**31,
        amdt.numero or amdt.amendement_id,
    )


def _additionnel(amdt: Amendement) -> str | None:
    if not (amdt.position and amdt.division):
        return None
    d = amdt.division
    return f"{amdt.position.capitalize()} l’{d[:1].lower()}{d[1:]}"


def rejouer(base: dict[str, list[tuple[int, str]]], amendements: Iterable[Amendement]) -> Rejeu:
    """`base` : article → alinéas numérotés, dans l'ordre du texte. `amendements` : les
    amendements adoptés sur ce texte."""
    rang = {article: i for i, article in enumerate(base)}
    rejeu = Rejeu(articles={a: Article(al) for a, al in base.items()}, additionnels={})
    deja: set[tuple[str, str]] = set()
    groupes: dict[tuple[str, str], Commit] = {}
    for amdt in sorted(amendements, key=lambda a: _cle_tri(a, rang)):
        article = amdt.division or ""
        cle = (article, norme(texte_brut(amdt.dispositif or "")))
        if cle[1] and cle in deja:  # identique à un amendement déjà appliqué
            groupes[cle].amendement_ids.append(amdt.amendement_id)
            continue
        deja.add(cle)
        ops = operations(amdt.dispositif, _additionnel(amdt))
        commit = Commit([amdt.amendement_id], article, "non structuré")
        groupes[cle] = commit
        rejeu.commits.append(commit)
        if not ops or all(op.type in ("autre", "credits") for op in ops):
            continue
        nouveaux = [op for op in ops if op.type == "insere" and _ADDITIONNEL.match(op.cible or "")]
        if nouveaux:
            rejeu.additionnels[f"add:{amdt.amendement_id}"] = [
                norme(t) for op in nouveaux for t in (op.apres or "").split("\n") if t.strip()
            ]
            commit.statut, commit.appliquees = "appliqué", len(nouveaux)
            continue
        cible = rejeu.articles.get(article)
        if cible is None:
            commit.statut = "article absent"
            continue
        faites, ratees = cible.appliquer(ops, amdt.alinea)
        commit.appliquees, commit.non_appliquees = faites, ratees
        commit.statut = "appliqué" if not ratees else "partiel" if faites else "non appliqué"
    return rejeu


_MENTION = re.compile(r"\((?:nouveau|supprimés?|non modifiés?)\)\s*", re.IGNORECASE)
_MOT = re.compile(r"\w+", re.UNICODE)


def mots(alineas: Iterable[str]) -> list[str]:
    """Le texte en mots, sans ce que la commission ajoute en relisant : mentions
    « (nouveau) », guillemets d'ouverture, ponctuation."""
    return [m.lower() for t in alineas for m in _MOT.findall(_MENTION.sub("", norme(t)))]


def similarite(obtenu: Iterable[str], attendu: Iterable[str]) -> float:
    """Ressemblance mot à mot (0 à 1) de deux textes entiers, ordre compris."""
    a, b = mots(obtenu), mots(attendu)
    if not a and not b:
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def concordance(obtenu: Iterable[str], attendu: Iterable[str]) -> float:
    """Part des alinéas attendus retrouvés à l'identique (multiensemble, sans tenir compte de
    l'article qui les porte : la commission renumérote souvent)."""
    cible = Counter(norme(t) for t in attendu)
    total = sum(cible.values())
    if not total:
        return 1.0
    trouves = cible & Counter(norme(t) for t in obtenu)
    return sum(trouves.values()) / total
