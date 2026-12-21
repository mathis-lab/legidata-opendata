from legidata_api.rejeu import Amendement, concordance, rejouer

BASE = {
    "Article 1er": [
        (1, "Le code est ainsi modifié :"),
        (2, "1° Le mot : « deux » est remplacé par le mot : « trois » ;"),
        (3, "2° Le second alinéa est supprimé."),
    ],
    "Article 2": [(1, "La présente loi entre en vigueur le 1er janvier 2027.")],
}


def amdt(
    id_: str, division: str, dispositif: str, position: str | None = None, ordre: int | None = None
) -> Amendement:
    return Amendement(id_, division, None, position, dispositif, ordre)


def test_chaine_en_numerotation_du_texte_de_base() -> None:
    # Le premier ajoute un alinéa après l'alinéa 1 ; le second vise toujours « l'alinéa 3 »
    # du texte déposé, devenu le quatrième.
    rejeu = rejouer(
        BASE,
        [
            amdt(
                "A1",
                "Article 1er",
                "<p>Après l'alinéa 1, insérer un alinéa ainsi rédigé :</p>"
                "<p>« 1° A Le titre est complété ; »</p>",
                ordre=1,
            ),
            amdt(
                "A2",
                "Article 1er",
                "<p>À l'alinéa 3, remplacer le mot : « second » par le mot : « dernier ».</p>",
                ordre=2,
            ),
        ],
    )
    assert [c.statut for c in rejeu.commits] == ["appliqué", "appliqué"]
    assert rejeu.articles["Article 1er"].alineas() == [
        "Le code est ainsi modifié :",
        "1° A Le titre est complété ;",
        "1° Le mot : « deux » est remplacé par le mot : « trois » ;",
        "2° Le dernier alinéa est supprimé.",
    ]


def test_amendements_identiques_un_seul_commit() -> None:
    disp = "<p>Remplacer l'année : « 2027 » par l'année : « 2028 ».</p>"
    rejeu = rejouer(BASE, [amdt("B1", "Article 2", disp), amdt("B2", "Article 2", disp)])
    assert len(rejeu.commits) == 1
    assert rejeu.commits[0].amendement_ids == ["B1", "B2"]
    assert rejeu.articles["Article 2"].alineas() == [
        "La présente loi entre en vigueur le 1er janvier 2028."
    ]


def test_article_additionnel_et_cas_non_appliques() -> None:
    rejeu = rejouer(
        BASE,
        [
            amdt("C1", "Article 1er", "<p>Le Gouvernement remet un rapport.</p>", position="après"),
            amdt("C2", "Article 9", "<p>Supprimer cet article.</p>"),
            amdt("C3", "Article 2", ""),
        ],
    )
    statuts = {c.amendement_ids[0]: c.statut for c in rejeu.commits}
    assert statuts == {"C1": "appliqué", "C2": "article absent", "C3": "non structuré"}
    assert rejeu.additionnels == {"add:C1": ["Le Gouvernement remet un rapport."]}


def test_concordance() -> None:
    assert concordance(["a", "b", "b"], ["a", "b", "c", "b"]) == 0.75
    assert concordance([], []) == 1.0
