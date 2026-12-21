import os
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from legidata_api.app import Front, app
from legidata_api.config import Settings, get_settings

DATABASE_URL = os.environ.get("LEGIDATA_DATABASE_URL")
UNREACHABLE = "postgresql://legidata@127.0.0.1:1/legidata"

client = TestClient(app)


@pytest.fixture
def no_database() -> Iterator[None]:
    app.dependency_overrides[get_settings] = lambda: Settings(database_url=UNREACHABLE)
    yield
    app.dependency_overrides.clear()


def test_front_serves_index_on_its_routes_but_not_on_api_or_assets(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=app></div>")
    (tmp_path / "assets" / "index-abc.js").write_text("console.log(1)")
    web = FastAPI()
    web.mount("/", Front(directory=tmp_path, html=True))
    front = TestClient(web)
    for chemin in ("/", "/dossier/DLR5L17N54253", "/amendement/AMANR5L17PO1.2?x=1", "/scrutin/1"):
        response = front.get(chemin)
        assert response.status_code == 200
        assert "id=app" in response.text
    assert front.get("/assets/index-abc.js").text == "console.log(1)"
    assert front.get("/assets/index-disparu.js").status_code == 404
    assert front.get("/api/inconnue").status_code == 404


def test_unknown_api_route_is_not_the_front() -> None:
    assert client.get("/api/inconnue").status_code == 404


def test_healthz_does_not_need_the_database(no_database: None) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def test_readyz_fails_without_database(no_database: None) -> None:
    assert client.get("/readyz").status_code == 503


def test_imports_fails_without_database(no_database: None) -> None:
    assert client.get("/api/imports").status_code == 503


@pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent (docker compose up -d)")
def test_readyz_and_imports_with_database() -> None:
    assert client.get("/readyz").status_code == 200
    response = client.get("/api/imports")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_dossiers_fail_without_database(no_database: None) -> None:
    assert client.get("/api/dossiers").status_code == 503


# Données : ci/raw_fixture.sql (dbt), la loi n° 2025-732 de bout en bout.
with_marts = pytest.mark.skipif(not DATABASE_URL, reason="LEGIDATA_DATABASE_URL absent")


@with_marts
def test_search_ignores_case_and_accents() -> None:
    page = client.get("/api/dossiers", params={"q": "ANTISEMITISME"}).json()
    assert [d["dossier_id"] for d in page["items"]] == ["DLR5L17N50724"]
    assert page["total"] == 1


@with_marts
def test_search_by_statut() -> None:
    page = client.get("/api/dossiers", params={"statut": "promulgué"}).json()
    assert {d["statut"] for d in page["items"]} == {"promulgué"}


@with_marts
def test_dossier_links_both_chambers_and_the_law() -> None:
    d = client.get("/api/dossiers/DLR5L17N50724").json()
    assert d["senat_signet"] == "ppl24-026"
    assert d["statut"] == "promulgué"
    assert d["loi"]["jorftext_id"] == "JORFTEXT000051999999"
    assert {e["source"] for e in d["etapes"]} == {"an", "senat"}
    assert sum(a["n"] for a in d["amendements"]) == 5


@with_marts
def test_european_resolution_is_not_a_law() -> None:
    # Résolution européenne devenue définitive sans séance (art. 151-7 du Règlement de l'AN) :
    # adoptée, mais ni navette ni promulgation.
    d = client.get("/api/dossiers/DLR5L17N54253").json()
    assert (d["nature"], d["statut"]) == ("résolution", "adopté")
    assert d["senat_signet"] is None and d["loi"] is None
    page = client.get("/api/dossiers", params={"nature": "résolution"}).json()
    assert [r["dossier_id"] for r in page["items"]] == ["DLR5L17N54253"]
    d = client.get("/api/dossiers/DLR5L17N50724").json()
    assert d["nature"] == "loi"


@with_marts
def test_amendements_filter_by_assemblee() -> None:
    page = client.get(
        "/api/dossiers/DLR5L17N50724/amendements", params={"assemblee": "Sénat"}
    ).json()
    assert page["total"] == 2
    assert {a["assemblee"] for a in page["items"]} == {"Sénat"}


@with_marts
def test_dossier_says_who_carries_the_text() -> None:
    d = client.get("/api/dossiers/DLR5L17N50724").json()
    assert (d["initiative"], d["assemblee_depot"]) == ("parlementaire", "Sénat")
    assert d["date_procedure_acceleree"] == "2025-01-22"
    # Auteurs et rapporteur du Sénat lus dans Dosleg (cosignataire compris, nom remis en casse),
    # rapporteure de l'AN lue dans le dossier AN.
    assert [(i["role"], i["assemblee"], i["nom"]) for i in d["intervenants"]] == [
        ("auteur", "Sénat", "Laurent Lafon"),
        ("auteur", "Sénat", "Pierre Ouzoulias"),
        ("cosignataire", "Sénat", "Khalifé Khalifé"),
        ("rapporteur", "Sénat", "Khalifé Khalifé"),
        ("rapporteur", "AN", "Annie Vidal"),
    ]
    nomination = next(a for a in d["actes"] if a["code"] == "AN1-COM-FOND-NOMIN")
    assert nomination["rapporteurs"] == "Mme Annie Vidal"
    assert {a["etape_id"] for a in d["actes"]} <= {e["etape_id"] for e in d["etapes"]}


@with_marts
def test_irrecevable_amendment_has_its_reason_as_sort() -> None:
    a = client.get("/api/amendements/senat:3").json()
    assert a["sort"] == "Irrecevable art. 40 C"


@with_marts
def test_senat_amendment_withdrawn_before_review_and_government_author() -> None:
    retire = client.get("/api/amendements/senat:5").json()
    assert (retire["sort"], retire["auteur"]) == ("Retiré avant réunion", "commission des lois")
    gouvernement = client.get("/api/amendements/senat:4").json()
    assert gouvernement["auteur"] == "Gouvernement"


@with_marts
def test_unknown_dossier_is_404() -> None:
    assert client.get("/api/dossiers/inconnu").status_code == 404


@with_marts
def test_stats() -> None:
    response = client.get("/api/stats")
    assert response.headers["cache-control"] == "max-age=300"
    s = response.json()
    assert s["dossiers"] == 5
    assert s["lois"] == 2
    # Statuts déduits des actes AN : dossier L14 resté sans suite, rapport non législatif.
    statuts = {c["statut"]: c["n"] for c in s["statuts"]}
    assert statuts["non législatif"] == 1
    assert "inconnu" not in statuts
    natures = {c["nature"]: c["n"] for c in s["natures"]}
    assert natures == {"loi": 3, "résolution": 1, "autre": 1}
    # marts.amendement_annee : tous les amendements de la fixture sont datés.
    assert sum(a["n"] for a in s["amendements_par_annee"]) == s["amendements"]


@with_marts
def test_amendements_filters_and_natural_order() -> None:
    url = "/api/dossiers/DLR5L17N50724/amendements"
    page = client.get(url, params={"groupe": "UC"}).json()
    assert [a["numero"] for a in page["items"]] == ["12"]
    page = client.get(url, params={"q": "ouzoulias"}).json()
    assert [a["amendement_id"] for a in page["items"]] == ["senat:2"]
    page = client.get(url, params={"assemblee": "AN"}).json()
    assert [a["numero"] for a in page["items"]] == ["1", "2", "3"]  # ordre absent → numéro
    assert client.get(url, params={"tri": "inconnu"}).status_code == 422


@with_marts
def test_amendements_stats() -> None:
    s = client.get("/api/dossiers/DLR5L17N50724/amendements/stats").json()
    assert s["total"] == 5
    assert s["adoptes"] == 2
    assert {(g["groupe"], g["n"], g["adoptes"]) for g in s["groupes"]} == {
        ("EcoS", 3, 1),
        ("UC", 1, 1),
        ("CRCE-K", 1, 0),
    }
    assert s["divisions"][0] == {"division": "Article 3", "n": 2, "adoptes": 1, "premier": 12}
    sen = client.get(
        "/api/dossiers/DLR5L17N50724/amendements/stats", params={"assemblee": "Sénat"}
    ).json()
    assert sen["total"] == 2


@with_marts
def test_amendement_detail_with_operations_and_neighbours() -> None:
    a = client.get("/api/amendements/senat:1").json()
    assert a["auteur"] == "M. Laurent Lafon"
    assert a["avis_gouvernement"] == "Sagesse du Sénat"
    assert a["url"] == "https://www.senat.fr/amendements/2024-2025/336/Amdt_12.html"
    assert a["operations"] == [
        {
            "type": "remplace",
            "cible": "Alinéa 4",
            "position": None,
            "ancre": None,
            "avant": "peut prendre",
            "apres": "prend",
        }
    ]
    assert a["precedent"] is None
    assert a["suivant"] == "senat:2"
    assert a["dossier"]["dossier_id"] == "DLR5L17N50724"

    parent = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000001").json()
    assert [s["numero"] for s in parent["sous_amendements"]] == ["2"]
    assert parent["operations"][0]["ancre"] == "fonctions"
    sous = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000002").json()
    assert sous["parent"]["numero"] == "1"
    assert sous["precedent"] == parent["amendement_id"]
    assert client.get("/api/amendements/inconnu").status_code == 404


@with_marts
def test_amendement_detail_with_article_before_and_after() -> None:
    a = client.get("/api/amendements/senat:1").json()["texte"]
    assert a["article"] == "Article 3"
    assert a["url"] == "https://www.senat.fr/leg/ppl24-336.html"
    assert (a["appliquees"], a["non_appliquees"]) == (1, 0)
    assert [ligne["numero"] for ligne in a["lignes"]] == [1, 2, 3, 4]
    assert a["lignes"][3] == {
        "numero": 4,
        "avant": "2° Le directeur peut prendre les mesures nécessaires.",
        "apres": "2° Le directeur prend les mesures nécessaires.",
    }
    an = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000001").json()["texte"]
    assert an["lignes"][4]["apres"] == (
        "« Les enseignants suivent une formation continue dans leurs fonctions"
        " puis tous les trois ans. »"
    )
    # Sous-amendement sans alinéa cité ni texte retrouvé : rien à montrer.
    sous = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000002").json()
    assert sous["texte"] is None


@with_marts
def test_dossier_lists_its_scrutins() -> None:
    d = client.get("/api/dossiers/DLR5L17N50724").json()
    assert d["scrutins"] == [
        {"assemblee": "AN", "objet_type": "amendement", "n": 1},
        {"assemblee": "AN", "objet_type": "ensemble", "n": 2},
        {"assemblee": "Sénat", "objet_type": "amendement", "n": 1},
        {"assemblee": "Sénat", "objet_type": "ensemble", "n": 1},
    ]
    page = client.get("/api/dossiers/DLR5L17N50724/scrutins").json()
    assert page["total"] == 5
    assert [(s["assemblee"], s["objet_type"]) for s in page["items"]] == [
        ("Sénat", "amendement"),
        ("Sénat", "ensemble"),
        ("AN", "amendement"),
        ("AN", "ensemble"),
        ("AN", "ensemble"),  # vote solennel : dossier lu dans le titre du texte
    ]
    suite = client.get("/api/dossiers/DLR5L17N50724/scrutins?limit=2&offset=2").json()
    assert (suite["total"], len(suite["items"])) == (5, 2)
    assert suite["items"] == page["items"][2:4]
    filtre = client.get("/api/dossiers/DLR5L17N50724/scrutins?assemblee=AN&objet=ensemble").json()
    assert filtre["total"] == 2


@with_marts
def test_dossier_versions_from_the_text_to_the_law() -> None:
    v = client.get("/api/dossiers/DLR5L17N50724/versions").json()
    assert [(x["assemblee"], x["nature"], x["rang"]) for x in v] == [
        ("AN", "déposé", 1),
        ("JO", "promulgué", 2),
    ]
    assert v[1]["parent_version_id"] == v[0]["version_id"]
    assert v[0]["archive"] is True
    assert v[0]["amendements"] >= v[0]["adoptes"]
    assert client.get("/api/dossiers/inconnu/versions").json() == []


@with_marts
def test_amendement_detail_with_its_scrutin() -> None:
    a = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000001").json()
    assert [s["scrutin_id"] for s in a["scrutins"]] == ["an:VTANR5L17V100"]
    assert a["scrutins"][0]["sort"] == "rejeté"


@with_marts
def test_scrutin_detail_with_votes_by_group() -> None:
    s = client.get("/api/scrutins/an:VTANR5L17V100").json()
    assert s["dossier"]["dossier_id"] == "DLR5L17N50724"
    assert [a["amendement_id"] for a in s["amendements"]] == [
        "an:AMANR5L17PO717460B1050P0D1N000001"
    ]
    assert s["groupes"] == [
        {
            "groupe": "EcoS",
            "pour": 1,
            "contre": 1,
            "abstention": 1,
            "non_votant": 0,
            "membres": 5,
            "position_majoritaire": "pour",
        }
    ]
    dupont = next(v for v in s["votes"] if v["elu_id"] == "an:PA794710")
    assert (dupont["elu"], dupont["position"]) == ("M. Jean Dupont", "pour")
    senat = client.get("/api/scrutins/senat:2024-150").json()
    assert senat["titre"].startswith("l'amendement n° 12 de M. Lafon à l’article 3")
    assert {v["mention"] for v in senat["votes"]} == {None, "Président de séance"}


@with_marts
def test_unknown_scrutin_is_404() -> None:
    assert client.get("/api/scrutins/an:VTANR5L17V9999").status_code == 404


@with_marts
def test_scrutin_14e_linked_through_the_text_title() -> None:
    page = client.get("/api/dossiers/DLR5L14N28814/scrutins").json()
    assert [s["scrutin_id"] for s in page["items"]] == ["an:VTANR5L14V7"]


@with_marts
def test_senat_group_is_the_one_of_the_vote_day() -> None:
    s = client.get("/api/scrutins/senat:2024-150").json()
    lafon = next(v for v in s["votes"] if v["elu_id"] == "senat:19050R")
    assert lafon["groupe"] == "UC"  # signatures de février 2025 ; groupe actuel : LIRT


@with_marts
def test_senat_scrutin_without_scr_row_is_rebuilt_from_votes() -> None:
    s = client.get("/api/scrutins/senat:2024-152").json()
    assert (s["pour"], s["contre"], s["sort"]) == (1, 1, "rejeté")
    assert s["url"] == "https://www.senat.fr/scrutin-public/2024/scr2024-152.html"


@with_marts
def test_amendement_left_pending_after_the_decision_is_not_examined() -> None:
    a = client.get("/api/amendements/an:AMANR5L17PO717460B1050P0D1N000003").json()
    assert a["sort"] == "Non examiné"


@with_marts
def test_planned_sitting_is_not_a_past_step() -> None:
    d = client.get("/api/dossiers/DLR5L14N28814").json()
    assert d["date_debut"] == "2012-09-26"  # dépôt, pas la nomination du rapporteur
    assert d["date_derniere_etape"] == "2012-09-26"
    assert d["date_prevue"] == (date.today() + timedelta(days=30)).isoformat()
    assert d["an_url"] == "https://www.assemblee-nationale.fr/dyn/14/dossiers/DLR5L14N28814"
