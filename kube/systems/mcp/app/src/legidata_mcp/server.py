"""Serveur MCP legidata : outils en lecture seule au-dessus de l'API (kube/systems/api).

Le serveur ne touche pas la base : il appelle l'API du ns, qui ne lit que `marts` avec un
rôle en lecture seule. Ses réponses sont celles de l'API, sauf le HTML des amendements
(dispositif, exposé) rendu en texte. Transport : streamable HTTP sans état sur /mcp (une
requête = un échange), donc plusieurs réplicas possibles sans affinité de session.
"""

from typing import Annotated, Any, Literal

import httpx
import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from legidata_mcp.config import Settings
from legidata_mcp.html import texte

INSTRUCTIONS = """\
Legidata : parcours parlementaire des lois françaises (Assemblée nationale, Sénat, Journal
officiel), lu dans les open data officielles et mis à jour chaque nuit. Pour un texte, chercher
le dossier (rechercher_dossiers), lire sa fiche (lire_dossier), puis ses amendements
(statistiques_amendements pour la vue d'ensemble, lister_amendements pour le détail,
lire_amendement pour un amendement). etat_base dit ce que contient la base et sa fraîcheur.
Citer l'identifiant du dossier ou de l'amendement et le lien officiel (an_url, senat_url, url)
quand ils existent."""

LECTURE = ToolAnnotations(read_only_hint=True, open_world_hint=False, idempotent_hint=True)

Statut = Literal[
    "promulgué", "adopté", "rejeté", "caduc", "retiré", "fusionné", "en cours", "non législatif"
]
Nature = Literal["loi", "résolution", "autre"]
Assemblee = Literal["AN", "Sénat"]
Id = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[^/?#\s]+$")]


def build(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> MCPServer:
    """Serveur et ses outils ; `transport` remplace le réseau dans les tests."""
    api = httpx.AsyncClient(
        base_url=settings.api_url, timeout=settings.api_timeout, transport=transport
    )
    mcp = MCPServer(name="legidata", title="Legidata", instructions=INSTRUCTIONS)

    async def get(path: str, params: dict[str, Any] | None = None) -> Any:
        query = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        try:
            response = await api.get(path, params=query)
        except httpx.HTTPError as e:
            raise ToolError(f"API legidata injoignable ({type(e).__name__})") from e
        if response.status_code == 404:
            raise ToolError(response.json().get("detail", "introuvable"))
        if response.status_code == 503:
            raise ToolError("base legidata indisponible ou marts pas encore construits")
        if response.is_error:
            raise ToolError(f"API legidata : HTTP {response.status_code}")
        return response.json()

    @mcp.tool(annotations=LECTURE)
    async def etat_base() -> dict[str, Any]:
        """Volumes de la base (dossiers, lois, amendements), dossiers par statut, amendements
        par année et assemblée, et dernier chargement réussi de chaque source officielle."""
        stats = await get("/api/stats")
        return {**stats, "imports": await get("/api/imports")}

    @mcp.tool(annotations=LECTURE)
    async def rechercher_dossiers(
        q: Annotated[
            str, Field(description="Mots cherchés (tous requis) : titre, n° de loi, identifiant")
        ] = "",
        statut: Statut | None = None,
        nature: Nature | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 20,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Dossiers législatifs (AN et Sénat fusionnés) dont le titre, l'intitulé, le numéro de
        loi ou l'identifiant contiennent tous les mots de `q`, sans casse ni accents, les plus
        récents d'abord. `total` = nombre de résultats, pour paginer avec `offset`.
        `nature` : loi (navette entre les chambres, puis promulgation), résolution (avis ou
        décision d'une seule assemblée : ni navette ni promulgation) ou autre (contrôle :
        rapports, missions, motions de censure…)."""
        params = {
            "q": q,
            "statut": statut,
            "nature": nature,
            "limit": limit,
            "offset": offset,
        }
        return dict(await get("/api/dossiers", params))

    @mcp.tool(annotations=LECTURE)
    async def lire_dossier(dossier_id: Id) -> dict[str, Any]:
        """Fiche d'un dossier : nature (loi, résolution, autre), étapes dans les deux chambres,
        loi publiée au Journal officiel (LEGI, DOLE), liens officiels, et nombre d'amendements
        par assemblée et par sort. Une résolution n'a ni navette ni promulgation."""
        return dict(await get(f"/api/dossiers/{dossier_id}"))

    @mcp.tool(annotations=LECTURE)
    async def lister_amendements(
        dossier_id: Id,
        assemblee: Assemblee | None = None,
        sort: Annotated[
            str | None, Field(description="Sort exact (ex. « Adopté ») ; « — » = sans sort")
        ] = None,
        groupe: Annotated[str | None, Field(description="Groupe politique exact")] = None,
        division: Annotated[str | None, Field(description="Article visé exact")] = None,
        q: Annotated[str, Field(description="Mots cherchés : numéro, auteur, article")] = "",
        tri: Literal["ordre", "date", "date_desc"] = "ordre",
        limit: Annotated[int, Field(ge=1, le=200)] = 50,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Amendements d'un dossier, paginés, filtrables. Les valeurs exactes des filtres
        (sorts, groupes, articles) sont dans statistiques_amendements."""
        params = {
            "assemblee": assemblee,
            "sort": sort,
            "groupe": groupe,
            "division": division,
            "q": q,
            "tri": tri,
            "limit": limit,
            "offset": offset,
        }
        return dict(await get(f"/api/dossiers/{dossier_id}/amendements", params))

    @mcp.tool(annotations=LECTURE)
    async def statistiques_amendements(
        dossier_id: Id, assemblee: Assemblee | None = None
    ) -> dict[str, Any]:
        """Répartition des amendements d'un dossier : sorts, groupes (avec adoptés), articles
        visés, auteurs, dépôts par semaine, organes d'examen."""
        params = {"assemblee": assemblee}
        return dict(await get(f"/api/dossiers/{dossier_id}/amendements/stats", params))

    @mcp.tool(annotations=LECTURE)
    async def lire_amendement(amendement_id: Id) -> dict[str, Any]:
        """Fiche d'un amendement : auteur, groupe, avis, sort, dispositif et exposé des motifs
        (en texte), modifications lues dans le dispositif, article visé avant / après quand son
        texte est publié, sous-amendements, précédent / suivant dans le dossier."""
        fiche = dict(await get(f"/api/amendements/{amendement_id}"))
        for champ in ("dispositif", "expose"):
            fiche[champ] = texte(fiche.get(champ))
        return fiche

    return mcp


def app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> Starlette:
    """Application ASGI : /mcp + /healthz (sonde, sans appel à l'API)."""
    mcp = build(settings or Settings(), transport)
    asgi = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        # Le Host reçu est celui du Service (Pomerium le réécrit) : la CNP borne les clients,
        # la protection anti-rebinding DNS (pensée pour un serveur local) n'a rien à garder.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    asgi.router.routes.append(Route("/healthz", healthz, methods=["GET"]))
    return asgi


async def healthz(_: Request) -> Response:
    return JSONResponse({"status": "ok"})


def main() -> None:
    settings = Settings()
    uvicorn.run(app(settings), host=settings.host, port=settings.port, proxy_headers=True)
