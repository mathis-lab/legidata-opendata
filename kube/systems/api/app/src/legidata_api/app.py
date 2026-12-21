import re
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from psycopg import errors
from psycopg.rows import dict_row
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from legidata_api.config import Settings, get_settings
from legidata_api.dispositif import Operation, operations
from legidata_api.texte import ArticleAmende, appliquer

# Le build Vite (web/dist) est copié ici dans l'image ; absent en dev (Vite sert le front).
WEB_DIST = Path(__file__).parent / "static"

app = FastAPI(title="legidata", docs_url="/api/docs", openapi_url="/api/openapi.json")

SettingsDep = Annotated[Settings, Depends(get_settings)]
Conn = psycopg.Connection[dict[str, Any]]


class ImportStatus(BaseModel):
    source: str
    last_success_at: datetime | None
    failed_runs: int


Nature = Literal["loi", "résolution", "autre"]


class DossierResume(BaseModel):
    dossier_id: str
    titre: str | None
    type: str | None
    # loi (navette, promulgation), résolution (une seule assemblée) ou autre (contrôle).
    nature: Nature
    statut: str
    legislature: int | None
    loi_numero: str | None
    date_debut: date | None
    date_derniere_etape: date | None
    date_promulgation: date | None


class Page[T](BaseModel):
    total: int
    items: list[T]


class Loi(BaseModel):
    jorftext_id: str
    loi_numero: str | None
    nor: str | None
    date_texte: date | None
    date_publication: date | None
    titre: str | None
    legitext_id: str | None
    etat_consolide: str | None
    dole_id: str | None


class Etape(BaseModel):
    etape_id: str
    source: str
    code: str | None
    libelle: str | None
    assemblee: str | None
    date_debut: date | None
    date_fin: date | None
    date_prevue: date | None
    statut: str | None


class Acte(BaseModel):
    acte_id: str
    etape_id: str
    code: str | None
    libelle: str | None
    date_acte: date | None
    organe: str | None
    statut: str | None
    texte_numero: str | None
    rapporteurs: str | None


class Intervenant(BaseModel):
    assemblee: str | None
    role: str
    civilite: str | None
    nom: str
    qualite: str | None
    fonction: str | None
    document: str | None


class CompteAmendements(BaseModel):
    assemblee: str
    sort: str | None
    n: int


class CompteScrutins(BaseModel):
    assemblee: str
    objet_type: str
    n: int


class ScrutinResume(BaseModel):
    scrutin_id: str
    assemblee: str
    numero: int | None
    date_scrutin: date | None
    titre: str | None
    type_vote: str | None
    objet_type: str
    sort: str | None
    pour: int | None
    contre: int | None
    abstentions: int | None
    url: str | None


class Dossier(DossierResume):
    dossier_an_uid: str | None
    senat_signet: str | None
    lien_an_senat: str | None
    intitule: str | None
    procedure_an: str | None
    initiative: str | None
    assemblee_depot: str | None
    date_procedure_acceleree: date | None
    loi_nor: str | None
    jorftext_id: str | None
    senat_url: str | None
    an_url: str | None
    date_prevue: date | None
    loi: Loi | None
    etapes: list[Etape]
    actes: list[Acte]
    intervenants: list[Intervenant]
    amendements: list[CompteAmendements]
    # Décompte seulement : un dossier peut en avoir des milliers, la liste est paginée
    # (/api/dossiers/{id}/scrutins).
    scrutins: list[CompteScrutins]


class TexteVersion(BaseModel):
    """Version officielle du texte d'un dossier (marts.texte_version) : un « tag » de la
    navette, avec les amendements déposés et adoptés sur ce texte."""

    version_id: str
    rang: int
    parent_version_id: str | None
    assemblee: str
    lecture: str | None
    nature: str
    statut: str | None
    texte_uid: str
    texte_cle: str | None
    date_version: date | None
    url: str | None
    archive: bool
    amendements: int
    adoptes: int


class Amendement(BaseModel):
    amendement_id: str
    dossier_id: str | None
    assemblee: str
    numero: str | None
    organe_examen: str | None
    date_depot: date | None
    sort: str | None
    auteur: str | None
    groupe: str | None
    division: str | None
    parent_id: str | None


class DossierRef(BaseModel):
    dossier_id: str
    titre: str | None


class AmendementDetail(Amendement):
    date_sort: date | None
    auteur_type: str | None
    signataires: str | None
    groupe_libelle: str | None
    position: str | None
    alinea: int | None
    avis_commission: str | None
    avis_gouvernement: str | None
    dispositif: str | None
    expose: str | None
    url: str | None
    operations: list[Operation]
    # Article visé, avant / après, quand son texte est publié (marts.alinea).
    texte: ArticleAmende | None
    dossier: DossierRef | None
    # Scrutins publics qui ont mis l'amendement aux voix (vide : vote à main levée).
    scrutins: list[ScrutinResume]
    parent: Amendement | None
    sous_amendements: list[Amendement]
    precedent: str | None
    suivant: str | None


class Vote(BaseModel):
    elu_id: str
    elu: str | None
    groupe: str | None
    position: str | None
    par_delegation: bool
    mention: str | None


class GroupeVote(BaseModel):
    groupe: str | None
    pour: int
    contre: int
    abstention: int
    non_votant: int
    membres: int | None
    position_majoritaire: str | None


class Scrutin(ScrutinResume):
    legislature: int | None
    session_annee: int | None
    mode: str | None
    votants: int | None
    exprimes: int | None
    dossier: DossierRef | None
    amendements: list[Amendement]
    groupes: list[GroupeVote]
    votes: list[Vote]


class CompteGroupe(BaseModel):
    assemblee: str
    groupe: str | None
    n: int
    adoptes: int


class CompteDivision(BaseModel):
    division: str | None
    n: int
    adoptes: int
    premier: int | None


class CompteAuteur(BaseModel):
    assemblee: str
    auteur: str | None
    groupe: str | None
    n: int
    adoptes: int


class CompteSemaine(BaseModel):
    semaine: date
    assemblee: str
    n: int


class CompteOrgane(BaseModel):
    assemblee: str
    organe_examen: str | None
    n: int


class StatsAmendements(BaseModel):
    total: int
    adoptes: int
    sorts: list[CompteAmendements]
    groupes: list[CompteGroupe]
    divisions: list[CompteDivision]
    auteurs: list[CompteAuteur]
    semaines: list[CompteSemaine]
    organes: list[CompteOrgane]


class CompteStatut(BaseModel):
    statut: str
    n: int


class CompteNature(BaseModel):
    nature: Nature
    n: int


class CompteAnnee(BaseModel):
    annee: int
    assemblee: str
    n: int
    adoptes: int


class Stats(BaseModel):
    dossiers: int
    lois: int
    amendements: int
    statuts: list[CompteStatut]
    natures: list[CompteNature]
    amendements_par_annee: list[CompteAnnee]


def connect(settings: Settings) -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(settings.database_url, connect_timeout=3, row_factory=dict_row)


def marts(settings: SettingsDep) -> Iterator[Conn]:
    """Connexion pour les routes qui lisent les marts : 503 si la base ou dbt manquent."""
    try:
        conn = connect(settings)
    except psycopg.Error as e:
        raise HTTPException(status_code=503, detail="base injoignable") from e
    with conn:
        try:
            yield conn
        except (errors.UndefinedTable, errors.InvalidSchemaName) as e:
            raise HTTPException(status_code=503, detail="marts pas encore construits") from e
        except psycopg.OperationalError as e:
            raise HTTPException(status_code=503, detail="base injoignable") from e


MartsDep = Annotated[Conn, Depends(marts)]

# Recherche insensible à la casse et aux accents, sans extension (unaccent) : les deux côtés
# passent par le même translate().
ACCENTS = "àáâäãåçèéêëìíîïñòóôöõùúûüýÿ"
SANS_ACCENTS = "aaaaaaceeeeiiiinooooouuuuyy"


def fold(expr: str) -> str:
    return f"translate(lower({expr}), '{ACCENTS}', '{SANS_ACCENTS}')"


RESUME = """d.dossier_id, d.titre, d.type, d.nature, d.statut, d.legislature, d.loi_numero,
    d.date_debut, d.date_derniere_etape, d.date_promulgation"""

AMENDEMENT = """a.amendement_id, a.dossier_id, a.assemblee, a.numero, a.organe_examen, a.date_depot,
    a.sort, a.auteur, a.groupe, a.division, a.parent_id"""
ADOPTE = "count(*) FILTER (WHERE a.sort ~* '^adopt')"
# Tri naturel dans une assemblée : numéro d'ordre, puis numéro (CL52, COM-3…).
ORDRE = "a.assemblee, a.ordre NULLS LAST, a.numero, a.amendement_id"
SCRUTIN = """s.scrutin_id, s.assemblee, s.numero, s.date_scrutin, s.titre, s.type_vote,
    s.objet_type, s.sort, s.pour, s.contre, s.abstentions, s.url"""
TRIS = {
    "ordre": ORDRE,
    "date": f"a.date_depot NULLS LAST, {ORDRE}",
    "date_desc": f"a.date_depot DESC NULLS LAST, {ORDRE}",
}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness : le process répond, sans toucher la base."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz(settings: SettingsDep) -> dict[str, str]:
    """Readiness : la base répond."""
    try:
        with connect(settings) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as e:
        raise HTTPException(status_code=503, detail="base injoignable") from e
    return {"status": "ok"}


@app.get("/api/imports")
def list_imports(settings: SettingsDep) -> list[ImportStatus]:
    """Dernier import réussi par source (marts.import_status, construit par dbt)."""
    try:
        with connect(settings) as conn:
            rows = conn.execute(
                "SELECT source, last_success_at, failed_runs"
                " FROM marts.import_status ORDER BY source"
            ).fetchall()
    except (errors.UndefinedTable, errors.InvalidSchemaName):
        return []  # dbt pas encore passé
    except psycopg.Error as e:
        raise HTTPException(status_code=503, detail="base injoignable") from e
    return [ImportStatus(**row) for row in rows]


@app.get("/api/stats")
def stats(conn: MartsDep, response: Response) -> Stats:
    """Volumes et répartition des dossiers par statut et par nature."""
    # Les marts changent une fois par nuit : le navigateur garde l'accueil 5 min.
    response.headers["Cache-Control"] = "max-age=300"
    statuts = conn.execute(
        "SELECT statut, count(*) AS n FROM marts.dossier GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    natures = conn.execute(
        "SELECT nature, count(*) AS n FROM marts.dossier GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    row = conn.execute(
        "SELECT (SELECT count(*) FROM marts.loi) AS lois,"
        " (SELECT count(*) FROM marts.amendement) AS amendements"
    ).fetchone()
    assert row is not None
    annees = conn.execute(
        "SELECT annee, assemblee, n, adoptes FROM marts.amendement_annee ORDER BY 1, 2"
    ).fetchall()
    return Stats(
        dossiers=sum(s["n"] for s in statuts),
        lois=row["lois"],
        amendements=row["amendements"],
        statuts=[CompteStatut(**s) for s in statuts],
        natures=[CompteNature(**n) for n in natures],
        amendements_par_annee=[CompteAnnee(**a) for a in annees],
    )


@app.get("/api/dossiers")
def search_dossiers(
    conn: MartsDep,
    q: str = "",
    statut: str | None = None,
    nature: Nature | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DossierResume]:
    """Dossiers dont le titre, l'intitulé, le numéro de loi ou l'identifiant contiennent
    tous les mots de `q`, les plus récents d'abord."""
    mots = [f"%{m}%" for m in q.split()]
    texte = "coalesce(d.titre, '') || ' ' || coalesce(d.intitule, '') || ' ' || "
    texte += "coalesce(d.loi_numero, '') || ' ' || d.dossier_id"
    rows = conn.execute(
        f"""SELECT {RESUME}, count(*) OVER () AS total
        FROM marts.dossier d
        WHERE {fold(texte)} LIKE ALL (SELECT {fold("m")} FROM unnest(%(mots)s::text[]) m)
          AND (%(statut)s::text IS NULL OR d.statut = %(statut)s)
          AND (%(nature)s::text IS NULL OR d.nature = %(nature)s)
        ORDER BY coalesce(d.date_promulgation, d.date_derniere_etape, d.date_debut)
                 DESC NULLS LAST, d.dossier_id
        LIMIT %(limit)s OFFSET %(offset)s""",
        {"mots": mots, "statut": statut, "nature": nature, "limit": limit, "offset": offset},
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    return Page(total=total, items=[DossierResume(**r) for r in rows])


@app.get("/api/dossiers/{dossier_id}")
def get_dossier(conn: MartsDep, dossier_id: str) -> Dossier:
    """Fiche d'un dossier : auteurs et rapporteurs, parcours dans les deux chambres (étapes
    et actes), loi publiée, amendements, scrutins."""
    row = conn.execute(
        f"""SELECT {RESUME}, d.dossier_an_uid, d.senat_signet, d.lien_an_senat, d.intitule,
            d.procedure_an, d.initiative, d.assemblee_depot, d.date_procedure_acceleree,
            d.loi_nor, d.jorftext_id, d.senat_url, d.an_url, d.date_prevue
        FROM marts.dossier d WHERE d.dossier_id = %s""",
        (dossier_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="dossier inconnu")
    loi = None
    if row["jorftext_id"]:
        loi = conn.execute(
            """SELECT jorftext_id, loi_numero, nor, date_texte, date_publication, titre,
                legitext_id, etat_consolide, dole_id
            FROM marts.loi WHERE jorftext_id = %s""",
            (row["jorftext_id"],),
        ).fetchone()
    etapes = conn.execute(
        """SELECT etape_id, source, code, libelle, assemblee, date_debut, date_fin, date_prevue,
            statut
        FROM marts.etape WHERE dossier_id = %s
        ORDER BY date_debut NULLS LAST, source, etape_id""",
        (dossier_id,),
    ).fetchall()
    actes = conn.execute(
        """SELECT acte_id, etape_id, code, libelle, date_acte, organe, statut, texte_numero,
            rapporteurs
        FROM marts.acte WHERE dossier_id = %s ORDER BY date_acte NULLS LAST, acte_id""",
        (dossier_id,),
    ).fetchall()
    # Auteurs dans l'ordre de signature, puis rapporteurs dans l'ordre de la navette.
    intervenants = conn.execute(
        """SELECT assemblee, role, civilite, nom, qualite, fonction, document
        FROM marts.intervenant WHERE dossier_id = %s
        ORDER BY role NOT IN ('auteur', 'cosignataire'), assemblee <> %s, assemblee,
                 role, ordre NULLS LAST, nom""",
        (dossier_id, row["assemblee_depot"] or ""),
    ).fetchall()
    amendements = conn.execute(
        """SELECT assemblee, sort, count(*) AS n FROM marts.amendement
        WHERE dossier_id = %s GROUP BY 1, 2 ORDER BY 1, 3 DESC""",
        (dossier_id,),
    ).fetchall()
    scrutins = conn.execute(
        """SELECT assemblee, objet_type, count(*) AS n FROM marts.scrutin
        WHERE dossier_id = %s GROUP BY 1, 2 ORDER BY 1, 2""",
        (dossier_id,),
    ).fetchall()
    return Dossier(
        **row,
        loi=Loi(**loi) if loi else None,
        etapes=[Etape(**e) for e in etapes],
        actes=[Acte(**a) for a in actes],
        intervenants=[Intervenant(**i) for i in intervenants],
        amendements=[CompteAmendements(**a) for a in amendements],
        scrutins=[CompteScrutins(**r) for r in scrutins],
    )


@app.get("/api/dossiers/{dossier_id}/versions")
def list_versions(conn: MartsDep, dossier_id: str) -> list[TexteVersion]:
    """Versions officielles du texte d'un dossier, dans l'ordre de la navette (déposé,
    commission, adopté… puis la loi au JO), chacune avec ses amendements."""
    rows = conn.execute(
        """SELECT v.version_id, v.rang, v.parent_version_id, v.assemblee, v.lecture, v.nature,
            v.statut, v.texte_uid, v.texte_cle, v.date_version, v.url, v.archive,
            count(a.amendement_id) AS amendements,
            count(a.amendement_id) FILTER (WHERE a.sort ~* '^adopt') AS adoptes
        FROM marts.texte_version v
        LEFT JOIN marts.amendement a
            ON a.dossier_id = v.dossier_id AND a.texte_cle = v.texte_cle
            AND a.assemblee = v.assemblee
        WHERE v.dossier_id = %s
        GROUP BY v.version_id, v.rang, v.parent_version_id, v.assemblee, v.lecture, v.nature,
            v.statut, v.texte_uid, v.texte_cle, v.date_version, v.url, v.archive
        ORDER BY v.rang""",
        (dossier_id,),
    ).fetchall()
    return [TexteVersion(**r) for r in rows]


@app.get("/api/dossiers/{dossier_id}/scrutins")
def list_scrutins(
    conn: MartsDep,
    dossier_id: str,
    assemblee: str | None = None,
    objet: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ScrutinResume]:
    """Scrutins publics d'un dossier, dans l'ordre chronologique, filtrables par assemblée et
    par objet (amendement, article, ensemble, motion, autre)."""
    rows = conn.execute(
        f"""SELECT {SCRUTIN}, count(*) OVER () AS total
        FROM marts.scrutin s
        WHERE s.dossier_id = %(dossier)s
          AND (%(assemblee)s::text IS NULL OR s.assemblee = %(assemblee)s)
          AND (%(objet)s::text IS NULL OR s.objet_type = %(objet)s)
        ORDER BY s.date_scrutin NULLS LAST, s.assemblee, s.numero
        LIMIT %(limit)s OFFSET %(offset)s""",
        {
            "dossier": dossier_id,
            "assemblee": assemblee,
            "objet": objet,
            "limit": limit,
            "offset": offset,
        },
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    return Page(total=total, items=[ScrutinResume(**r) for r in rows])


@app.get("/api/dossiers/{dossier_id}/amendements")
def list_amendements(
    conn: MartsDep,
    dossier_id: str,
    assemblee: str | None = None,
    sort: str | None = None,
    groupe: str | None = None,
    division: str | None = None,
    q: str = "",
    tri: Literal["ordre", "date", "date_desc"] = "ordre",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[Amendement]:
    """Amendements d'un dossier, filtrables par assemblée, sort, groupe, division visée et
    mots (numéro, auteur, division). « — » filtre les valeurs absentes."""
    mots = [f"%{m}%" for m in q.split()]
    texte = (
        "coalesce(a.numero, '') || ' ' || coalesce(a.auteur, '') || ' ' || coalesce(a.division, '')"
    )

    def egal(col: str, param: str) -> str:
        return (
            f"(%({param})s::text IS NULL OR a.{col} IS NOT DISTINCT FROM nullif(%({param})s, '—'))"
        )

    rows = conn.execute(
        f"""SELECT {AMENDEMENT}, count(*) OVER () AS total
        FROM marts.amendement a
        WHERE a.dossier_id = %(dossier)s
          AND (%(assemblee)s::text IS NULL OR a.assemblee = %(assemblee)s)
          AND {egal("sort", "sort")} AND {egal("groupe", "groupe")}
          AND {egal("division", "division")}
          AND {fold(texte)} LIKE ALL (SELECT {fold("m")} FROM unnest(%(mots)s::text[]) m)
        ORDER BY {TRIS[tri]}
        LIMIT %(limit)s OFFSET %(offset)s""",
        {
            "dossier": dossier_id,
            "assemblee": assemblee,
            "sort": sort,
            "groupe": groupe,
            "division": division,
            "mots": mots,
            "limit": limit,
            "offset": offset,
        },
    ).fetchall()
    total = rows[0]["total"] if rows else 0
    return Page(total=total, items=[Amendement(**r) for r in rows])


@app.get("/api/dossiers/{dossier_id}/amendements/stats")
def stats_amendements(
    conn: MartsDep, dossier_id: str, assemblee: str | None = None
) -> StatsAmendements:
    """Répartition des amendements d'un dossier : sorts, groupes, divisions visées, auteurs,
    dépôts par semaine, organes d'examen."""
    p = {"dossier": dossier_id, "assemblee": assemblee}
    where = (
        "a.dossier_id = %(dossier)s"
        " AND (%(assemblee)s::text IS NULL OR a.assemblee = %(assemblee)s)"
    )

    def q(sql: str) -> list[dict[str, Any]]:
        return conn.execute(sql.replace("{where}", where), p).fetchall()

    sorts = q(
        "SELECT a.assemblee, a.sort, count(*) AS n FROM marts.amendement a"
        " WHERE {where} GROUP BY 1, 2 ORDER BY 1, 3 DESC"
    )
    groupes = q(
        f"SELECT a.assemblee, a.groupe, count(*) AS n, {ADOPTE} AS adoptes FROM marts.amendement a"
        " WHERE {where} GROUP BY 1, 2 ORDER BY 3 DESC"
    )
    divisions = q(
        f"SELECT a.division, count(*) AS n, {ADOPTE} AS adoptes, min(a.ordre) AS premier"
        " FROM marts.amendement a WHERE {where} GROUP BY 1 ORDER BY 2 DESC"
    )
    auteurs = q(
        "SELECT a.assemblee, a.auteur, min(a.groupe) AS groupe, count(*) AS n,"
        f" {ADOPTE} AS adoptes FROM marts.amendement a WHERE {{where}} AND a.auteur IS NOT NULL"
        " GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 15"
    )
    semaines = q(
        "SELECT date_trunc('week', a.date_depot)::date AS semaine, a.assemblee, count(*) AS n"
        " FROM marts.amendement a WHERE {where} AND a.date_depot IS NOT NULL"
        " GROUP BY 1, 2 ORDER BY 1, 2"
    )
    organes = q(
        "SELECT a.assemblee, a.organe_examen, count(*) AS n FROM marts.amendement a WHERE {where}"
        " GROUP BY 1, 2 ORDER BY 3 DESC"
    )
    return StatsAmendements(
        total=sum(g["n"] for g in groupes),
        adoptes=sum(g["adoptes"] for g in groupes),
        sorts=[CompteAmendements(**r) for r in sorts],
        groupes=[CompteGroupe(**r) for r in groupes],
        divisions=[CompteDivision(**r) for r in divisions],
        auteurs=[CompteAuteur(**r) for r in auteurs],
        semaines=[CompteSemaine(**r) for r in semaines],
        organes=[CompteOrgane(**r) for r in organes],
    )


def _article_additionnel(row: dict[str, Any]) -> str | None:
    """« Après l’article 2 » pour un article additionnel de l'AN (place publiée à part)."""
    if not (row["position"] and row["division"]):
        return None
    division = row["division"]
    return f"{row['position'].capitalize()} l’{division[:1].lower()}{division[1:]}"


_ARTICLE_ADDITIONNEL = re.compile(r"(?:après|avant)\s+l['’]article\b", re.IGNORECASE)


def _texte(conn: Conn, row: dict[str, Any], ops: list[Operation]) -> ArticleAmende | None:
    """L'article visé, avant et après l'amendement. Rien pour un article additionnel (il
    n'existe pas encore) ni quand le texte amendé n'est pas publié."""
    if row["position"] or not (row["texte_cle"] and row["division"]):
        return None
    if any(op.type == "insere" and _ARTICLE_ADDITIONNEL.match(op.cible or "") for op in ops):
        return None  # Sénat : la place de l'article additionnel n'est que dans le dispositif
    alineas = conn.execute(
        """SELECT alinea, texte, url FROM marts.alinea
        WHERE assemblee = %s AND texte_cle = %s AND article = %s ORDER BY alinea""",
        (row["assemblee"], row["texte_cle"], row["division"]),
    ).fetchall()
    if not alineas:
        return None
    lignes, faites, ratees = appliquer(
        [(a["alinea"], a["texte"]) for a in alineas], ops, row["alinea"]
    )
    return ArticleAmende(
        article=row["division"],
        url=alineas[0]["url"],
        lignes=lignes,
        appliquees=faites,
        non_appliquees=ratees,
    )


@app.get("/api/amendements/{amendement_id}")
def get_amendement(conn: MartsDep, amendement_id: str) -> AmendementDetail:
    """Fiche d'un amendement : texte, opérations lues dans le dispositif, sous-amendements,
    voisins dans le dossier (même assemblée, ordre naturel)."""
    row = conn.execute(
        f"""SELECT {AMENDEMENT}, a.ordre, a.date_sort, a.auteur_type, a.signataires,
            a.groupe_libelle, a.position, a.alinea, a.avis_commission, a.avis_gouvernement,
            a.dispositif, a.expose, a.url, a.texte_cle, d.titre AS dossier_titre
        FROM marts.amendement a LEFT JOIN marts.dossier d USING (dossier_id)
        WHERE a.amendement_id = %s""",
        (amendement_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="amendement inconnu")
    parent = None
    if row["parent_id"]:
        parent = conn.execute(
            f"SELECT {AMENDEMENT} FROM marts.amendement a WHERE a.amendement_id = %s",
            (row["parent_id"],),
        ).fetchone()
    sous = conn.execute(
        f"SELECT {AMENDEMENT} FROM marts.amendement a WHERE a.parent_id = %s ORDER BY {ORDRE}",
        (amendement_id,),
    ).fetchall()
    voisins: dict[str, str | None] = {}
    if row["dossier_id"]:
        # Comparaison de lignes sur la clé du tri naturel (ordre absent = en dernier).
        cle = "(coalesce(a.ordre, 2147483647), coalesce(a.numero, ''), a.amendement_id)"
        val = "(coalesce(%(ordre)s::int, 2147483647), coalesce(%(numero)s::text, ''), %(id)s::text)"
        for nom, op, sens in (("precedent", "<", "DESC"), ("suivant", ">", "ASC")):
            v = conn.execute(
                f"""SELECT a.amendement_id FROM marts.amendement a
                WHERE a.dossier_id = %(dossier)s AND a.assemblee = %(assemblee)s
                  AND {cle} {op} {val}
                ORDER BY coalesce(a.ordre, 2147483647) {sens}, coalesce(a.numero, '') {sens},
                         a.amendement_id {sens}
                LIMIT 1""",
                {
                    "dossier": row["dossier_id"],
                    "assemblee": row["assemblee"],
                    "ordre": row["ordre"],
                    "numero": row["numero"],
                    "id": amendement_id,
                },
            ).fetchone()
            voisins[nom] = v["amendement_id"] if v else None
    scrutins = conn.execute(
        f"""SELECT {SCRUTIN} FROM marts.scrutin s
        JOIN marts.scrutin_amendement l USING (scrutin_id)
        WHERE l.amendement_id = %s ORDER BY s.date_scrutin, s.numero""",
        (amendement_id,),
    ).fetchall()
    ops = operations(row["dispositif"], _article_additionnel(row))
    return AmendementDetail(
        **row,
        operations=ops,
        texte=_texte(conn, row, ops),
        dossier=DossierRef(dossier_id=row["dossier_id"], titre=row["dossier_titre"])
        if row["dossier_id"]
        else None,
        scrutins=[ScrutinResume(**r) for r in scrutins],
        parent=Amendement(**parent) if parent else None,
        sous_amendements=[Amendement(**r) for r in sous],
        precedent=voisins.get("precedent"),
        suivant=voisins.get("suivant"),
    )


@app.get("/api/scrutins/{scrutin_id}")
def get_scrutin(conn: MartsDep, scrutin_id: str) -> Scrutin:
    """Fiche d'un scrutin public : résultat, amendements mis aux voix, décompte par groupe et
    vote de chaque élu."""
    row = conn.execute(
        f"""SELECT {SCRUTIN}, s.legislature, s.session_annee, s.mode, s.votants, s.exprimes,
            s.dossier_id, d.titre AS dossier_titre
        FROM marts.scrutin s LEFT JOIN marts.dossier d USING (dossier_id)
        WHERE s.scrutin_id = %s""",
        (scrutin_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="scrutin inconnu")
    amendements = conn.execute(
        f"""SELECT {AMENDEMENT} FROM marts.amendement a
        JOIN marts.scrutin_amendement l USING (amendement_id)
        WHERE l.scrutin_id = %s ORDER BY {ORDRE}""",
        (scrutin_id,),
    ).fetchall()
    # Votes nominatifs par groupe, plus l'effectif et la position majoritaire publiés
    # (absents, et non-nommés des scrutins « dissidents »), pour l'hémicycle.
    groupes = conn.execute(
        """WITH v AS (
            SELECT coalesce(groupe, '') AS cle, count(*) AS n,
                count(*) FILTER (WHERE position = 'pour') AS pour,
                count(*) FILTER (WHERE position = 'contre') AS contre,
                count(*) FILTER (WHERE position = 'abstention') AS abstention,
                count(*) FILTER (WHERE position LIKE 'non-votant%%') AS non_votant
            FROM marts.vote WHERE scrutin_id = %(id)s GROUP BY 1
        ), g AS (
            SELECT coalesce(groupe, '') AS cle, sum(membres)::int AS membres,
                min(position_majoritaire) AS position_majoritaire
            FROM marts.scrutin_groupe WHERE scrutin_id = %(id)s GROUP BY 1
        )
        SELECT nullif(coalesce(v.cle, g.cle), '') AS groupe, coalesce(v.pour, 0) AS pour,
            coalesce(v.contre, 0) AS contre, coalesce(v.abstention, 0) AS abstention,
            coalesce(v.non_votant, 0) AS non_votant, g.membres, g.position_majoritaire
        FROM v FULL JOIN g USING (cle)
        ORDER BY coalesce(g.membres, v.n) DESC, 1""",
        {"id": scrutin_id},
    ).fetchall()
    votes = conn.execute(
        """SELECT elu_id, elu, groupe, position, par_delegation, mention
        FROM marts.vote WHERE scrutin_id = %s ORDER BY groupe NULLS LAST, elu""",
        (scrutin_id,),
    ).fetchall()
    return Scrutin(
        **row,
        dossier=DossierRef(dossier_id=row["dossier_id"], titre=row["dossier_titre"])
        if row["dossier_id"]
        else None,
        amendements=[Amendement(**r) for r in amendements],
        groupes=[GroupeVote(**g) for g in groupes],
        votes=[Vote(**v) for v in votes],
    )


class Front(StaticFiles):
    """Le front route par le chemin (/dossier/<id>…) : tout chemin inconnu renvoie index.html,
    sauf /api/… (404 de l'API) et /assets/… (un bundle disparu ne doit pas devenir du HTML)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404 or path.split("/", 1)[0] in ("api", "assets"):
                raise
            return await super().get_response("index.html", scope)


if WEB_DIST.is_dir():
    app.mount("/", Front(directory=WEB_DIST, html=True), name="web")
