import json
from typing import Any

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from starlette.testclient import TestClient

from legidata_mcp.config import Settings
from legidata_mcp.html import texte
from legidata_mcp.server import app, build

DOSSIER = {"dossier_id": "DLR5L16N46539", "titre": "Loi climat", "statut": "promulgué"}


def api(request: httpx.Request) -> httpx.Response:
    """Fausse API legidata : quelques routes, et les paramètres reçus en écho."""
    path, params = request.url.path, dict(request.url.params)
    if path == "/api/stats":
        return httpx.Response(200, json={"dossiers": 3, "lois": 1, "amendements": 10})
    if path == "/api/imports":
        return httpx.Response(200, json=[{"source": "an", "failed_runs": 0}])
    if path == "/api/dossiers":
        return httpx.Response(200, json={"total": 1, "items": [DOSSIER], "params": params})
    if path == "/api/dossiers/DLR5L16N46539/amendements":
        return httpx.Response(200, json={"total": 0, "items": [], "params": params})
    if path == "/api/amendements/AMANR5L16PO1":
        return httpx.Response(
            200,
            json={
                "amendement_id": "AMANR5L16PO1",
                "dispositif": "<p>Supprimer&nbsp;l'alinéa 2.</p><p></p><p>Puis   rédiger</p>",
                "expose": None,
            },
        )
    if path == "/api/dossiers/inconnu":
        return httpx.Response(404, json={"detail": "dossier inconnu"})
    return httpx.Response(503, json={"detail": "marts pas encore construits"})


SETTINGS = Settings(api_url="http://legidata-api")


def structured(result: Any) -> Any:
    return result.structured_content


async def call(name: str, args: dict[str, Any]) -> Any:
    mcp = build(SETTINGS, httpx.MockTransport(api))
    return await mcp.call_tool(name, args)


def test_texte_garde_un_alinea_par_ligne() -> None:
    html = "<p>Supprimer&nbsp;l'alinéa 2.</p><p></p><p>Puis   rédiger</p>"
    assert texte(html) == "Supprimer l'alinéa 2.\nPuis rédiger"
    assert texte(None) is None


@pytest.mark.anyio
async def test_outils_en_lecture_seule() -> None:
    tools = await build(SETTINGS).list_tools()
    assert {t.name for t in tools} == {
        "etat_base",
        "rechercher_dossiers",
        "lire_dossier",
        "lister_amendements",
        "statistiques_amendements",
        "lire_amendement",
    }
    for tool in tools:
        assert tool.annotations is not None and tool.annotations.read_only_hint


@pytest.mark.anyio
async def test_etat_base_joint_stats_et_imports() -> None:
    result = await call("etat_base", {})
    assert structured(result)["dossiers"] == 3
    assert structured(result)["imports"][0]["source"] == "an"


@pytest.mark.anyio
async def test_parametres_vides_non_transmis() -> None:
    result = await call("rechercher_dossiers", {"q": "climat"})
    assert structured(result)["params"] == {"q": "climat", "limit": "20", "offset": "0"}
    result = await call("lister_amendements", {"dossier_id": "DLR5L16N46539", "sort": "—"})
    assert structured(result)["params"]["sort"] == "—"
    assert "groupe" not in structured(result)["params"]


@pytest.mark.anyio
async def test_amendement_en_texte() -> None:
    result = await call("lire_amendement", {"amendement_id": "AMANR5L16PO1"})
    assert structured(result)["dispositif"] == "Supprimer l'alinéa 2.\nPuis rédiger"
    assert structured(result)["expose"] is None


@pytest.mark.anyio
async def test_erreurs_de_l_api_lisibles() -> None:
    mcp = build(SETTINGS, httpx.MockTransport(api))
    with pytest.raises(ToolError, match="dossier inconnu"):
        await mcp.call_tool("lire_dossier", {"dossier_id": "inconnu"})
    with pytest.raises(ToolError, match="marts pas encore construits"):
        await mcp.call_tool("lire_dossier", {"dossier_id": "autre"})


@pytest.mark.anyio
async def test_identifiant_sans_chemin() -> None:
    mcp = build(SETTINGS, httpx.MockTransport(api))
    with pytest.raises(ToolError):
        await mcp.call_tool("lire_dossier", {"dossier_id": "../stats"})


def test_http_sans_etat() -> None:
    """Un client MCP 2025 (initialize puis tools/call) sur /mcp, sans session."""
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(app(SETTINGS, httpx.MockTransport(api))) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        init = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"},
                },
            },
        )
        assert init.status_code == 200, init.text
        assert init.json()["result"]["serverInfo"]["name"] == "legidata"
        call = client.post(
            "/mcp",
            headers={**headers, "Mcp-Protocol-Version": "2025-06-18"},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "etat_base", "arguments": {}},
            },
        )
        assert call.status_code == 200, call.text
        contenu = call.json()["result"]
        assert not contenu.get("isError")
        assert json.loads(contenu["content"][0]["text"])["lois"] == 1
