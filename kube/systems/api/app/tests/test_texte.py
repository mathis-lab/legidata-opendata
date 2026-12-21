from legidata_api.dispositif import Operation, operations
from legidata_api.texte import Ligne, appliquer, numeros

ARTICLE = [
    (1, "Le code est ainsi modifié :"),
    (2, "1° Au premier alinéa, le mot : « deux » est remplacé par le mot : « trois » ;"),
    (3, "2° Le second alinéa est supprimé ;"),
    (4, "3° L'article L. 2 est complété par les mots : « au plus tard »."),
]


def apres(ops: list[Operation], defaut: int | None = None) -> list[tuple[int | None, str | None]]:
    lignes, _, _ = appliquer(ARTICLE, ops, defaut)
    return [(ligne.numero, ligne.apres) for ligne in lignes]


def test_numeros() -> None:
    assert numeros("l'alinéa 5") == [5]
    assert numeros("alinéas 3 à 5") == [3, 4, 5]
    assert numeros("les alinéas 2 et 7") == [2, 7]
    assert numeros("cet article") == []


def test_remplacement_dans_l_alinea_vise() -> None:
    ops = operations(
        "<p>À l’alinéa 4, substituer aux mots : « au plus tard » les mots : « avant »</p>"
    )
    lignes, faites, ratees = appliquer(ARTICLE, ops, None)
    assert (faites, ratees) == (1, 0)
    assert lignes[3] == Ligne(
        numero=4,
        avant="3° L’article L. 2 est complété par les mots : « au plus tard ».",
        apres="3° L’article L. 2 est complété par les mots : « avant ».",
    )
    assert all(ligne.avant == ligne.apres for ligne in lignes[:3])


def test_insertion_apres_un_mot_et_suppression_de_mots() -> None:
    ops = operations("<p>À l'alinéa 1, après le mot : « code », insérer le mot : « civil ».</p>")
    assert apres(ops)[0] == (1, "Le code civil est ainsi modifié :")
    ops = operations("<p>Alinéa 4</p><p>Supprimer les mots : « au plus tard ».</p>")
    assert apres(ops)[3] == (4, "3° L’article L. 2 est complété par les mots : « ».")


def test_suppression_et_ajout_d_alineas() -> None:
    ops = operations("<p>Supprimer l'alinéa 3.</p>")
    assert apres(ops)[2] == (3, None)
    ops = operations("<p>Après l'alinéa 1, insérer l'alinéa suivant :</p><p>« 1° A Nouveau ; »</p>")
    assert apres(ops)[:3] == [
        (1, "Le code est ainsi modifié :"),
        (None, "1° A Nouveau ;"),
        (2, ARTICLE[1][1]),
    ]
    ops = operations(
        "<p>Avant l'alinéa 2</p><p>Insérer un alinéa ainsi rédigé :</p><p>1° B Neuf ;</p>"
    )
    assert apres(ops)[1:3] == [(None, "1° B Neuf ;"), (2, ARTICLE[1][1])]
    ops = operations(
        "<p>Compléter cet article par un alinéa ainsi rédigé :</p><p>« 4° Un décret. »</p>"
    )
    assert apres(ops)[-1] == (None, "4° Un décret.")


def test_redaction_et_cet_alinea() -> None:
    ops = operations("<p>Rédiger ainsi l'alinéa 3 :</p><p>« 2° Le second alinéa reste. »</p>")
    assert apres(ops)[2] == (3, "2° Le second alinéa reste.")
    ops = operations("<p>Alinéa 3</p><p>Supprimer cet alinéa.</p>")
    assert apres(ops)[2] == (3, None)
    ops = operations("<p>Supprimer cet article.</p>")
    assert all(a is None for _, a in apres(ops))


def test_alinea_par_defaut_et_texte_introuvable() -> None:
    # Sénat : l'alinéa est dans Ameli, pas forcément dans le dispositif.
    ops = operations("<p>Remplacer les mots : « deux » par le mot : « quatre »</p>")
    assert apres(ops, defaut=2)[1][1] == (
        "1° Au premier alinéa, le mot : « quatre » est remplacé par le mot : « trois » ;"
    )
    ops = operations("<p>À l'alinéa 2, remplacer le mot : « cinq » par le mot : « six »</p>")
    _, faites, ratees = appliquer(ARTICLE, ops, None)
    assert (faites, ratees) == (0, 1)
    ops = operations("<p>À l'alinéa 9, supprimer les mots : « deux ».</p>")
    assert appliquer(ARTICLE, ops, None)[2] == 1


def test_article_additionnel_senat_sans_avant_apres() -> None:
    # Sénat : pas de position dans Ameli, la place n'est que dans le dispositif ; la division
    # est l'article d'à côté, qu'il ne faut pas montrer comme amendé.
    from legidata_api.app import _texte

    ops = operations(
        "<p>Après l'article 43, insérer un article additionnel ainsi rédigé :</p><p>Texte.</p>"
    )
    row = {"position": None, "texte_cle": "pjl07-090", "division": "Article 43", "alinea": None}
    assert _texte(None, row, ops) is None  # type: ignore[arg-type]


def test_alinea_en_toutes_lettres() -> None:
    from legidata_api.texte import en_chiffres

    assert en_chiffres("Après le onzième alinéa") == "Après l’alinéa 11"
    assert en_chiffres("au premier alinéa") == "à l’alinéa 1"
    # Alinéa d'une subdivision du texte modifié, pas de l'article amendé.
    assert en_chiffres("au second alinéa du I") == "au second alinéa du I"
    ops = operations(
        "<p>Après le deuxième alinéa</p><p>Insérer un alinéa ainsi rédigé :</p>"
        "<p>« 1° bis Nouveau ; »</p>"
    )
    assert apres(ops)[2] == (None, "1° bis Nouveau ;")
