"""Article amendé, avant et après : les opérations du dispositif appliquées au texte publié.

Le texte vient de marts.alinea (page du texte amendé sur le site de l'assemblée, découpée en
alinéas numérotés comme les cite le dispositif). Chaque opération vise un ou plusieurs alinéas
(« l'alinéa 5 », « alinéas 3 à 5 », « cet alinéa »), sinon l'alinéa de l'amendement, sinon
l'article entier. Une opération dont le texte n'est pas retrouvé (mots cités absents, texte
publié différent de celui amendé) n'est pas appliquée et compte dans `non_appliquees`.
"""

import re
from dataclasses import dataclass, field

from pydantic import BaseModel

from legidata_api.dispositif import Operation


class Ligne(BaseModel):
    numero: int | None  # alinéa du texte amendé ; None pour un alinéa ajouté
    avant: str | None  # None : alinéa ajouté
    apres: str | None  # None : alinéa supprimé


class ArticleAmende(BaseModel):
    article: str
    url: str | None
    lignes: list[Ligne]
    appliquees: int
    non_appliquees: int


def norme(s: str) -> str:
    """Espaces insécables, tirets insécables et apostrophes droites unifiés, comme les écrit
    l'un ou l'autre côté (page publiée, dispositif)."""
    s = s.replace("\xa0", " ").replace(" ", " ").replace("‑", "-").replace("'", "’")
    return re.sub(r"\s+", " ", s).strip()


_NUMEROS = re.compile(r"alinéas?\s+(\d{1,4})(?:\s*(à|et)\s*(\d{1,4}))?", re.IGNORECASE)
_CET_ALINEA = re.compile(r"\b(?:cet|ce même|même|ledit)\s+alinéa\b", re.IGNORECASE)
_ARTICLE = re.compile(r"\barticle\b", re.IGNORECASE)
_PLACE = re.compile(r"^\s*(après|avant)\s+l['’]alinéa\s+(\d{1,4})\b", re.IGNORECASE)


_ORDINAUX = [
    "premier",
    "deuxième",
    "troisième",
    "quatrième",
    "cinquième",
    "sixième",
    "septième",
    "huitième",
    "neuvième",
    "dixième",
    "onzième",
    "douzième",
    "treizième",
    "quatorzième",
    "quinzième",
    "seizième",
    "dix-septième",
    "dix-huitième",
    "dix-neuvième",
    "vingtième",
    "vingt-et-unième",
    "vingt-deuxième",
    "vingt-troisième",
    "vingt-quatrième",
    "vingt-cinquième",
    "vingt-sixième",
    "vingt-septième",
    "vingt-huitième",
    "vingt-neuvième",
    "trentième",
]
_RANG = {mot: i + 1 for i, mot in enumerate(_ORDINAUX)} | {"second": 2}
# « le onzième alinéa » (Sénat), sauf celui d'une subdivision (« le second alinéa du I »).
_ALINEA_ORDINAL = re.compile(
    r"\b(le|au|du)\s+(" + "|".join(sorted(_RANG, key=len, reverse=True)) + r")\s+alinéa\b"
    r"(?!\s+(?:du|de|des|d['’])\b)",
    re.IGNORECASE,
)


def en_chiffres(cible: str) -> str:
    """« Après le onzième alinéa » → « Après l’alinéa 11 », la forme que lisent `numeros`
    et l'insertion à une place."""

    def chiffre(m: re.Match[str]) -> str:
        article = {"le": "l’", "au": "à l’", "du": "de l’"}[m.group(1).lower()]
        return f"{article}alinéa {_RANG[m.group(2).lower()]}"

    return _ALINEA_ORDINAL.sub(chiffre, cible)


def numeros(cible: str) -> list[int]:
    m = _NUMEROS.search(cible)
    if not m:
        return []
    debut = int(m.group(1))
    if not m.group(3):
        return [debut]
    fin = int(m.group(3))
    if m.group(2).lower() == "et":
        return [debut, fin]
    return list(range(debut, fin + 1)) if 0 < fin - debut < 200 else [debut]


def _joindre(gauche: str, droite: str) -> str:
    if not gauche:
        return droite
    if not droite or droite[0] in ",.;:)" or gauche[-1] in "(":
        return gauche + droite
    return f"{gauche} {droite}"


@dataclass
class _Alinea:
    numero: int | None
    avant: str | None
    apres: str | None
    suivants: list["_Alinea"] = field(default_factory=list)  # alinéas ajoutés après
    precedents: list["_Alinea"] = field(default_factory=list)  # alinéas ajoutés avant


def _nouveaux(texte: str) -> list[_Alinea]:
    return [_Alinea(None, None, norme(t)) for t in texte.split("\n") if t.strip()]


class Article:
    """Un article au fil des amendements. Les alinéas gardent le numéro qu'ils ont dans le
    texte publié : les amendements d'un même texte le citent tous dans cette numérotation,
    même après qu'un amendement précédent en a ajouté ou supprimé."""

    def __init__(self, alineas: list[tuple[int, str]]) -> None:
        self.texte = [_Alinea(n, norme(t), norme(t)) for n, t in alineas]
        self.par_numero: dict[int | None, _Alinea] = {a.numero: a for a in self.texte}
        self.fin: list[_Alinea] = []  # alinéas ajoutés à la fin de l'article

    def appliquer(self, ops: list[Operation], alinea_defaut: int | None) -> tuple[int, int]:
        """Applique les opérations d'un amendement ; renvoie (appliquées, non appliquées)."""
        faites = ratees = 0
        courant = alinea_defaut
        for op in ops:
            cible = en_chiffres(op.cible or "")
            nums = numeros(cible)
            if nums:
                courant = nums[0]
            elif _CET_ALINEA.search(cible) or (not cible and courant is not None):
                nums = [courant] if courant is not None else []
            elif not _ARTICLE.search(cible) and courant is not None and op.type != "autre":
                nums = [courant]
            visees = (
                [self.par_numero[n] for n in nums if n in self.par_numero] if nums else self.texte
            )
            if nums and not visees:
                ratees += 1
                continue
            ok = _une(op, cible, nums, visees, self.texte, self.par_numero, self.fin)
            faites += ok
            ratees += not ok
        return faites, ratees

    def lignes(self) -> list[Ligne]:
        lignes: list[Ligne] = []
        for a in self.texte:
            for b in (*a.precedents, a, *a.suivants):
                lignes.append(Ligne(numero=b.numero, avant=b.avant, apres=b.apres))
        lignes.extend(Ligne(numero=None, avant=None, apres=b.apres) for b in self.fin)
        return lignes

    def alineas(self) -> list[str]:
        """Le texte courant, un alinéa par élément (alinéas supprimés exclus)."""
        return [ligne.apres for ligne in self.lignes() if ligne.apres]


def appliquer(
    alineas: list[tuple[int, str]], ops: list[Operation], alinea_defaut: int | None
) -> tuple[list[Ligne], int, int]:
    """Lignes de l'article après les opérations, et (appliquées, non appliquées)."""
    article = Article(alineas)
    faites, ratees = article.appliquer(ops, alinea_defaut)
    return article.lignes(), faites, ratees


def _une(
    op: Operation,
    cible: str,
    nums: list[int],
    visees: list[_Alinea],
    texte: list[_Alinea],
    par_numero: dict[int | None, _Alinea],
    fin: list[_Alinea],
) -> bool:
    vivantes = [a for a in visees if a.apres is not None]
    if op.type == "remplace" and op.avant and op.apres is not None:
        avant, apres = norme(op.avant), norme(op.apres)
        for a in vivantes:
            assert a.apres is not None
            if avant in a.apres:
                a.apres = a.apres.replace(avant, apres, 1)
                return True
        return False
    if op.type == "insere" and op.apres:
        apres = norme(op.apres)
        if op.ancre:
            ancre = norme(op.ancre)
            for a in vivantes:
                assert a.apres is not None
                i = a.apres.find(ancre)
                if i >= 0:
                    if op.position == "avant":
                        a.apres = _joindre(a.apres[:i].rstrip(), _joindre(apres, a.apres[i:]))
                    else:
                        j = i + len(ancre)
                        a.apres = _joindre(_joindre(a.apres[:j], apres), a.apres[j:].lstrip())
                    return True
            return False
        if place := _PLACE.match(cible):
            voisin = par_numero.get(int(place.group(2)))
            if voisin is None:
                return False
            if place.group(1).lower() == "avant":
                voisin.precedents.extend(_nouveaux(op.apres))
            else:
                voisin.suivants.extend(_nouveaux(op.apres))
            return True
        if op.position == "fin":
            if nums and len(vivantes) == 1 and vivantes[0].apres is not None:
                vivantes[0].apres = _joindre(vivantes[0].apres, apres)
            else:
                fin.extend(_nouveaux(op.apres))
            return True
        return False
    if op.type == "supprime":
        if op.avant:
            mots = norme(op.avant)
            for a in vivantes:
                assert a.apres is not None
                if mots in a.apres:
                    a.apres = norme(a.apres.replace(mots, "", 1)).replace(" ,", ",")
                    return True
            return False
        for a in vivantes:
            a.apres = None
        return bool(vivantes)
    if op.type == "redige" and op.apres:
        if not vivantes:
            return False
        lignes = [norme(t) for t in op.apres.split("\n") if t.strip()]
        if not nums and _ARTICLE.search(cible):
            for a in texte:
                a.apres = None
            fin.extend(_nouveaux(op.apres))
            return True
        vivantes[0].apres = lignes[0]
        vivantes[0].suivants.extend(_Alinea(None, None, t) for t in lignes[1:])
        for a in vivantes[1:]:
            a.apres = None
        return True
    return False
