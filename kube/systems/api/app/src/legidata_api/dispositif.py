"""Lecture du dispositif d'un amendement : les modifications qu'il apporte au texte.

Les sources publient le dispositif en HTML, rédigé selon les règles de légistique
(« À l'alinéa 5, après le mot : « x », insérer les mots : « y » »). Le texte amendé lui-même
n'est pas dans l'open data : on en tire donc les opérations (ce qui est retiré, ce qui est
ajouté, où), pas l'article complet avant et après.
"""

import html
import re
from typing import Literal

from pydantic import BaseModel

TypeOperation = Literal["remplace", "insere", "supprime", "redige", "credits", "autre"]


class Operation(BaseModel):
    type: TypeOperation
    cible: str | None = None  # partie du texte visée : « l'alinéa 5 », « cet article »…
    position: Literal["après", "avant", "fin"] | None = None
    ancre: str | None = None  # mots après (ou avant) lesquels on insère
    avant: str | None = None  # texte retiré
    apres: str | None = None  # texte ajouté


def texte_brut(source: str) -> str:
    """HTML du dispositif → texte, un paragraphe par ligne. Les entités sont parfois
    échappées deux fois (AN, 17e législature)."""
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</tr>|</h\d>|</div>", "\n", source)
    s = re.sub(r"(?i)</t[dh]>", "\t", s)
    s = re.sub(r"<[^>]*>", "", s)
    s = html.unescape(html.unescape(s))
    s = s.replace("\xa0", " ").replace(" ", " ").replace("‑", "-").replace("¶", "")
    lignes = (re.sub(r"[ \t]+", " ", ligne).strip() for ligne in s.split("\n"))
    return "\n".join(ligne for ligne in lignes if ligne)


def _citation(morceaux: list[str]) -> str:
    lignes = (ligne.strip() for ligne in "".join(morceaux).split("\n"))
    return "\n".join(ligne for ligne in lignes if ligne).strip()


def squelette(texte: str) -> tuple[str, list[str]]:
    """Remplace chaque citation de premier niveau (« … ») par ⟦n⟧ et renvoie les citations.

    Une citation sur plusieurs alinéas rouvre « à chaque alinéa sans le refermer : un « en
    début de ligne dans une citation continue la citation, il ne l'imbrique pas."""
    sortie: list[str] = []
    citations: list[str] = []
    courant: list[str] = []
    profondeur = 0
    debut_ligne = True
    for c in texte:
        if c == "«":
            if profondeur == 0:
                courant, profondeur = [], 1
                debut_ligne = False
                continue
            if debut_ligne:
                continue  # « de continuation
            profondeur += 1
        elif c == "»" and profondeur:
            profondeur -= 1
            if profondeur == 0:
                citations.append(_citation(courant))
                sortie.append(f"⟦{len(citations) - 1}⟧")
                continue
        (courant if profondeur else sortie).append(c)
        if c == "\n":
            debut_ligne = True
        elif not c.isspace():
            debut_ligne = False
    if profondeur:
        # Guillemet jamais fermé (coquille fréquente) : la citation court jusqu'à la fin. Un
        # « doublé à l'ouverture (« « …) annonce un alinéa cité dans une citation.
        c = _citation(courant)
        if c.startswith("«"):
            c = c[1:].removesuffix("»").strip()
        citations.append(c)
        sortie.append(f"⟦{len(citations) - 1}⟧")
    return "".join(sortie), citations


# Le Sénat (et parfois l'AN) cite sans guillemets : le texte visé ou ajouté est seul sur la
# ligne qui suit « les mots : », ou forme les alinéas qui suivent « ainsi rédigé : ».
_FIN_MOTS = re.compile(
    r"\b(?:mots?|signes?|chiffres?|nombres?|montants?|dates?|taux|références?|sigles?|termes?"
    r"|années?|pourcentages?|mentions?)\s*:$",
    re.IGNORECASE,
)
_FIN_REDACTION = re.compile(
    r"(?:rédigée?s?|suivante?s?|\b(?:rédiger\s+(?:ainsi|comme\s+suit)|rétablir)\b.*)\s*:$",
    re.IGNORECASE,
)
# Numéro de partie d'un dispositif en plusieurs parties : « II. – », « II – », « II. » (Sénat).
ROMAIN = r"[IVX]+(?:\.(?:\s*[–-])?|\s*[–-])"
_INSTRUCTION = re.compile(
    r"^(?:" + ROMAIN + r"|\d+°)\s*(?:après|avant|remplacer|supprimer|insérer|compléter|"
    r"rédiger|substituer|ajouter|rétablir|alinéas?|en\s+conséquence|pour\s+compenser)\b",
    re.IGNORECASE,
)


def guillemets(texte: str) -> str:
    """Met entre guillemets les citations publiées sans (voir plus haut)."""
    lignes = texte.split("\n")
    sortie: list[str] = []
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        sortie.append(ligne)
        i += 1
        if i == len(lignes) or lignes[i].startswith("«"):
            continue
        if _FIN_MOTS.search(ligne):
            sortie.append(f"« {lignes[i]} »")
            i += 1
        elif _FIN_REDACTION.search(ligne):
            j = i + 1
            while j < len(lignes) and not (
                _INSTRUCTION.match(lignes[j]) or _LIGNE_CIBLE.match(lignes[j])
            ):
                j += 1
            sortie.extend(["« " + lignes[i], *lignes[i + 1 : j]])
            sortie[-1] += " »"
            i = j
    return "\n".join(sortie)


Q = r"⟦(\d+)⟧"
F = re.IGNORECASE | re.DOTALL
_LIGNE_CIBLE = re.compile(
    r"^(?:" + ROMAIN + r"\s*)?((?:alinéas?|articles?|(?:après|avant)\s+(?:l['’](?:article|alinéa)"
    r"|le\s+\w+\s+alinéa))"
    r"\b[^.:⟦]{0,80})\.?$",
    F,
)
_CIBLE_EN_TETE = re.compile(
    r"^\s*(?:[–-]\s*)?(?:(?:" + ROMAIN + r"|\d+°)\s*)?(?:à|au|aux)\s+(.{1,120}?)\s*,\s*"
    r"(?=(?:après|avant|substituer|remplacer|supprimer|insérer|ajouter|compléter|rédiger)\b)",
    F,
)
_CREDITS = re.compile(r"modifier\s+ainsi\s+les\s+crédits|ouvrir\s+les\s+crédits", F)
_SUBSTITUER_A = re.compile(
    r"substituer\s+(?:à|au|aux)\s+(.+?)\s+(?:les?|la|l['’]|une?|deux|trois|quatre|cinq|six)\b"
    r"[^⟦]*?" + Q,
    F,
)
_SUBSTITUER = re.compile(r"(?:aux?|à\s+la|à\s+l['’])\s[^⟦]*?" + Q + r"[^⟦]*?" + Q, F)
_REMPLACER = re.compile(r"(?:remplacer|\bet)\s[^⟦]*?" + Q + r"[^⟦]*?\bpar\b[^⟦]*?" + Q, F)
_REMPLACER_TOUT = re.compile(r"remplacer\s+(.+?)\s+par\s[^⟦]*?" + Q, F)
_INSERER_ANCRE = re.compile(
    r"\b(après|avant)\s[^⟦]{0,80}?" + Q + r"[^⟦]*?\b(?:insérer|ajouter)\s[^⟦]*?" + Q, F
)
_COMPLETER = re.compile(r"compléter\s+(.*?)\s+par\s[^⟦]*?" + Q, F)
_REDIGER = re.compile(
    r"(?:rédiger\s+(?:ainsi|comme\s+suit)|rétablir)\s+(.*?)"
    r"\s*(?:dans\s+(?:la|sa)\s+rédaction\s+suivante)?\s*:?\s*" + Q,
    F,
)
_INSERER = re.compile(
    r"(?:\b(après|avant)\s+([^,⟦]{1,80}?)\s*,\s*)?\b(?:insérer|ajouter)\s[^⟦]*?" + Q, F
)
_ARTICLE_NOUVEAU = re.compile(
    r"\binsérer\s+(?:un|l['’])\s*article\s+(?:additionnel\s+)?(?:ainsi\s+rédigé|suivant)\s*:\s*", F
)
_SUPPRIMER = re.compile(r"\bsupprimer\b", F)
_SUPPRIMER_TOUT = re.compile(r"\bsupprimer\s+(.+?)\s*\.?$", F)
_NOUVEL_ITEM = re.compile(r"^(?:" + ROMAIN + r"|\d+°)\s")


def _phrases(squel: str) -> list[tuple[str | None, str]]:
    """Découpe en instructions, chacune avec la cible posée par une ligne seule
    (« Alinéa 4 », « Après l'article 11 ») qui la précède."""
    cible: str | None = None
    blocs: list[tuple[str | None, list[str]]] = [(None, [])]
    for ligne in squel.split("\n"):
        m = _LIGNE_CIBLE.match(ligne.strip())
        if m:
            cible = m.group(1).strip()
            blocs.append((cible, []))
        else:
            blocs[-1][1].append(ligne)
    phrases: list[tuple[str | None, str]] = []
    for c, lignes in blocs:
        # Une ligne « II. – … » ou « 2° … » ouvre une nouvelle instruction, même sans point.
        items: list[list[str]] = [[]]
        for ligne in lignes:
            if _NOUVEL_ITEM.match(ligne.strip()) and items[-1]:
                items.append([])
            items[-1].append(ligne)
        for item in items:
            for p in re.split(r"(?<=[a-zà-ÿ⟧)][.;])\s+", " ".join(item)):
                if p.strip():
                    phrases.append((c, p.strip()))
    return phrases


def operations(dispositif: str | None, article_additionnel: str | None = None) -> list[Operation]:
    """Opérations d'un dispositif HTML, dans l'ordre. Ce qui n'est pas reconnu devient une
    opération « autre » qui porte les citations (texte ajouté le plus souvent).

    `article_additionnel` (« Après l'article 2 ») : l'AN publie un article additionnel avec
    sa place à part et, pour dispositif, le seul texte du nouvel article ; les guillemets qu'il
    contient sont ses propres modifications d'autres codes, pas des opérations sur le texte."""
    if not dispositif:
        return []
    brut = texte_brut(dispositif)
    if article_additionnel and not _ARTICLE_NOUVEAU.search(brut):
        return [Operation(type="insere", cible=article_additionnel, apres=brut)]
    squel, cit = squelette(guillemets(brut))
    ops: list[Operation] = []
    phrases = _phrases(squel)
    for i, (cible_ligne, phrase) in enumerate(phrases):
        if _CREDITS.search(phrase):
            return [Operation(type="credits", cible=cible_ligne)]
        cible = cible_ligne
        m = _CIBLE_EN_TETE.match(phrase)
        if m:
            cible = m.group(1)
            phrase = phrase[m.end() :]
        if m := _ARTICLE_NOUVEAU.search(phrase):
            # Article additionnel : tout ce qui suit est le nouvel article, cité ou non.
            corps = " ".join(
                [phrase[m.end() :], *(p for c, p in phrases[i + 1 :] if c == cible_ligne)]
            )
            seul = re.fullmatch(r"\s*" + Q + r"\s*\.?\s*", corps)
            texte = (
                cit[int(seul.group(1))]
                if seul
                else re.sub(Q, lambda c: f"« {cit[int(c.group(1))]} »", corps)
            )
            if ou := re.match(r"\s*(après|avant)\s+(.+?)\s*,\s*$", phrase[: m.start()], F):
                cible = f"{ou.group(1).lower()} {ou.group(2)}"
            ops.append(Operation(type="insere", cible=cible, apres=texte.strip()))
            break
        ops.extend(_operations_phrase(phrase, cible, cit))
    return ops


def _position(mot: str | None) -> Literal["après", "avant"] | None:
    if not mot:
        return None
    return "avant" if mot.lower() == "avant" else "après"


def _operations_phrase(phrase: str, cible: str | None, cit: list[str]) -> list[Operation]:
    def q(i: str) -> str:
        return cit[int(i)]

    if re.search(r"\bsubstituer\b", phrase, F):
        paires = _SUBSTITUER.findall(phrase)
        if paires:
            return [
                Operation(type="remplace", cible=cible, avant=q(a), apres=q(b)) for a, b in paires
            ]
        if m := _SUBSTITUER_A.search(phrase):
            return [Operation(type="redige", cible=m.group(1), apres=q(m.group(2)))]
    if re.search(r"\bremplacer\b", phrase, F):
        paires = _REMPLACER.findall(phrase)
        if paires:
            return [
                Operation(type="remplace", cible=cible, avant=q(a), apres=q(b)) for a, b in paires
            ]
        m = _REMPLACER_TOUT.search(phrase)
        if m:
            return [Operation(type="redige", cible=m.group(1), apres=q(m.group(2)))]
    if m := _INSERER_ANCRE.search(phrase):
        ancre, ajout = q(m.group(2)), q(m.group(3))
        pos = _position(m.group(1))
        return [Operation(type="insere", cible=cible, position=pos, ancre=ancre, apres=ajout)]
    if m := _COMPLETER.search(phrase):
        return [Operation(type="insere", cible=m.group(1), position="fin", apres=q(m.group(2)))]
    if m := _REDIGER.search(phrase):
        return [Operation(type="redige", cible=m.group(1) or cible, apres=q(m.group(2)))]
    if m := _INSERER.search(phrase):
        ou: str | None = f"{m.group(1).lower()} {m.group(2)}" if m.group(2) else cible
        return [
            Operation(type="insere", cible=ou, position=_position(m.group(1)), apres=q(m.group(3)))
        ]
    if _SUPPRIMER.search(phrase):
        citees = re.findall(Q, phrase)
        if citees:
            return [Operation(type="supprime", cible=cible, avant=q(i)) for i in citees]
        if m := _SUPPRIMER_TOUT.search(phrase):
            return [Operation(type="supprime", cible=m.group(1))]
    return [Operation(type="autre", cible=cible, apres=q(i)) for i in re.findall(Q, phrase)]
