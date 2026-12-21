from legidata_api.dispositif import Operation, operations, squelette, texte_brut


def ops(html: str) -> list[dict[str, str | None]]:
    return [o.model_dump(exclude_none=True) for o in operations(html)]


def test_texte_brut_decode_les_entites_doublement_echappees() -> None:
    html = "<p>&amp;#x00C0;&amp;nbsp;l&#x2019;alin&#233;a 5</p><p>suite</p>"
    assert texte_brut(html) == "À l’alinéa 5\nsuite"


def test_squelette_citation_sur_plusieurs_alineas_et_imbriquee() -> None:
    squel, cit = squelette("insérer :\n« I. – L'article est « ainsi » rédigé ;\n« II. – Fin. »")
    assert squel == "insérer :\n⟦0⟧"
    assert cit == ["I. – L'article est « ainsi » rédigé ;\nII. – Fin."]


def test_insertion_apres_un_mot_an() -> None:
    html = (
        "<p>&#x00C0;&nbsp;l&#x2019;alin&#x00E9;a&nbsp;5, apr&#x00E8;s la seconde occurrence"
        " du mot&nbsp;:</p>"
        "<p>&#x00AB;&nbsp;fonctions&nbsp;&#x00BB;,&nbsp;</p><p>ins&#x00E9;rer les mots&nbsp;:</p>"
        "<p>&#x00AB;&nbsp;puis tous les trois ans&nbsp;&#x00BB;.</p>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "cible": "l’alinéa 5",
            "position": "après",
            "ancre": "fonctions",
            "apres": "puis tous les trois ans",
        }
    ]


def test_remplacement_senat_avec_ligne_de_cible() -> None:
    html = (
        "<p>Alinéa 4</p><p>Remplacer les mots&#160;:</p><p>&#171;&#160;peut prendre&#160;&#187;</p>"
        "<p>par le mot&#160;:</p><p>&#171;&#160;prend&#160;&#187;</p>"
    )
    assert ops(html) == [
        {"type": "remplace", "cible": "Alinéa 4", "avant": "peut prendre", "apres": "prend"}
    ]


def test_substitutions_multiples() -> None:
    html = (
        "<p>I. – À la première phrase de l'alinéa 2, substituer aux mots : « deux ans » les mots :"
        " « trois ans » et au mot : « mois » le mot : « semaines ».</p>"
    )
    assert ops(html) == [
        {
            "type": "remplace",
            "cible": "la première phrase de l'alinéa 2",
            "avant": "deux ans",
            "apres": "trois ans",
        },
        {
            "type": "remplace",
            "cible": "la première phrase de l'alinéa 2",
            "avant": "mois",
            "apres": "semaines",
        },
    ]


def test_suppressions() -> None:
    assert ops("<p>Supprimer cet article.</p>") == [{"type": "supprime", "cible": "cet article"}]
    assert ops("<p>Alinéa 6</p><p>Supprimer cet alinéa.</p>") == [
        {"type": "supprime", "cible": "cet alinéa"}
    ]
    assert ops("<p>À l'alinéa 3, supprimer les mots : « au plus tard ».</p>") == [
        {"type": "supprime", "cible": "l'alinéa 3", "avant": "au plus tard"}
    ]


def test_redaction_completion_et_article_additionnel() -> None:
    assert ops("<p>Rédiger ainsi l'alinéa 3 :</p><p>« Le maire informe le préfet. »</p>") == [
        {"type": "redige", "cible": "l'alinéa 3", "apres": "Le maire informe le préfet."}
    ]
    assert ops(
        "<p>Compléter cet article par un alinéa ainsi rédigé :</p>"
        "<p>« Un décret fixe les modalités. »</p>"
    ) == [
        {
            "type": "insere",
            "cible": "cet article",
            "position": "fin",
            "apres": "Un décret fixe les modalités.",
        }
    ]
    html = (
        "<p>Après l’article 11</p><p>Insérer un article additionnel ainsi rédigé :</p>"
        "<p>L’article 225-12-2 du code pénal est complété par les mots : « ou d’un mineur ».</p>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "cible": "Après l’article 11",
            "apres": (
                "L’article 225-12-2 du code pénal est complété par les mots : « ou d’un mineur »."
            ),
        }
    ]
    assert ops(
        "<p>Après l'article 2, insérer l'article suivant :</p><p>« Art. 2 bis. – Texte. »</p>"
    ) == [{"type": "insere", "cible": "après l'article 2", "apres": "Art. 2 bis. – Texte."}]


def test_insertion_d_alinea_et_credits() -> None:
    assert ops("<p>Après l'alinéa 2, insérer l'alinéa suivant :</p><p>« Texte nouveau. »</p>") == [
        {
            "type": "insere",
            "cible": "après l'alinéa 2",
            "position": "après",
            "apres": "Texte nouveau.",
        }
    ]
    html = (
        "<p>Modifier ainsi les crédits des programmes :</p>"
        "<table><tr><td>Programme</td></tr></table>"
    )
    assert operations(html) == [Operation(type="credits")]


def test_inconnu_garde_les_citations() -> None:
    assert ops("<p>Viser aussi : « les communes ».</p>") == [
        {"type": "autre", "apres": "les communes"}
    ]
    assert operations(None) == []


# Cas réels qui échappaient à la lecture (échantillon de la base, octobre 2026).


def test_senat_sans_guillemets() -> None:
    html = (
        "<body><p>I.&#160;&#8211;&#160;Alin&#233;a 14</p>\r\n<p>Apr&#232;s le mot&#160;:</p>\r\n"
        "<p>tir&#233;s</p>\r\n<p>ins&#233;rer les mots&#160;:</p>\r\n"
        "<p>des activit&#233;s cin&#233;raires,</p>\r\n"
        "<p>II. &#8211; Compl&#233;ter cet article par un paragraphe ainsi r&#233;dig&#233; :<br />"
        "&#8230;. &#8211; La perte de recettes est compens&#233;e.</p></body>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "cible": "Alinéa 14",
            "position": "après",
            "ancre": "tirés",
            "apres": "des activités cinéraires,",
        },
        {
            "type": "insere",
            "cible": "cet article",
            "position": "fin",
            "apres": "…. – La perte de recettes est compensée.",
        },
    ]
    html = (
        "<body><p>1&#176; Remplacer les mots :</p>\r\n<p>sur la base</p>\r\n"
        "<p>par les mots :</p>\r\n<p>au vu</p>\r\n"
        "<p>2&#176; Remplacer la derni&#232;re occurrence du mot :</p>\r\n<p>et</p>\r\n"
        "<p>par le signe :</p>\r\n<p>,</p>\r\n<p></p></body>"
    )
    assert ops(html) == [
        {"type": "remplace", "avant": "sur la base", "apres": "au vu"},
        {"type": "remplace", "avant": "et", "apres": ","},
    ]
    html = (
        "<body><p>Apr&#232;s les mots :</p>\r\n<p>&#171; du sous-sol, &#187;</p>\r\n"
        "<p>Ajouter les mots :&#160;</p>\r\n<p>&#171; des installations, &#187;</p></body>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "position": "après",
            "ancre": "du sous-sol,",
            "apres": "des installations,",
        }
    ]

    # Sénat : « Après l'alinéa 7 » seul sur sa ligne, puis l'insertion sans guillemets.
    html = (
        "<body><p>Apr&#232;s l'alin&#233;a 7</p>\r\n<p>Ins&#233;rer un paragraphe ainsi "
        "r&#233;dig&#233; :</p>\r\n<p>I bis. - Le code est ainsi modifi&#233;.</p></body>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "cible": "Après l'alinéa 7",
            "apres": "I bis. - Le code est ainsi modifié.",
        }
    ]


def test_redaction_sans_guillemets_et_retablissement() -> None:
    html = (
        "<p>R&#x00E9;diger ainsi cet article&nbsp;:&nbsp;</p><p>I.&nbsp;&#x2013;&nbsp;Les PME"
        " peuvent b&#x00E9;n&#x00E9;ficier d&#x2019;un cr&#x00E9;dit d&#x2019;imp&#x00F4;t.</p>"
        "<p>II.&nbsp;&#x2013;&nbsp;Le cr&#x00E9;dit est assis sur les"
        " r&#x00E9;mun&#x00E9;rations.</p>"
    )
    assert ops(html) == [
        {
            "type": "redige",
            "cible": "cet article",
            "apres": (
                "I. – Les PME peuvent bénéficier d’un crédit d’impôt.\n"
                "II. – Le crédit est assis sur les rémunérations."
            ),
        }
    ]
    html = (
        "<p>R&#x00E9;tablir cet article&nbsp;dans la r&#x00E9;daction suivante&nbsp;:</p>"
        "<p>Le code p&#x00E9;nal est ainsi modifi&#x00E9;&nbsp;:</p>"
        "<p>1&#x00B0;&nbsp;L&#x2019;article&nbsp;222&#x2011;25 est abrog&#x00E9;.</p>"
    )
    assert ops(html) == [
        {
            "type": "redige",
            "cible": "cet article",
            "apres": "Le code pénal est ainsi modifié :\n1° L’article 222-25 est abrogé.",
        }
    ]


def test_guillemets_mal_fermes_et_substitution_d_alineas() -> None:
    html = (
        "<p>Apr&#x00E8;s l&#x2019;alin&#x00E9;a&nbsp;41, ins&#x00E9;rer l&#x2019;alin&#x00E9;a"
        " suivant&nbsp;:</p><p>&#x00AB;&nbsp;&#x00AB;&nbsp;Pour la recherche des manquements."
        "&nbsp;&#x00BB;</p>"
    )
    assert ops(html) == [
        {
            "type": "insere",
            "cible": "après l’alinéa 41",
            "position": "après",
            "apres": "Pour la recherche des manquements.",
        }
    ]
    html = (
        "<p>R&#x00E9;diger ainsi l&#x2019;alin&#x00E9;a&nbsp;11&nbsp;:</p><p>&#x00AB;&nbsp;II."
        "&nbsp;&#x2013;&nbsp;L&#x2019;article est compl&#x00E9;t&#x00E9; par les mots&nbsp;:"
        " &#x00AB;&nbsp;ainsi que pour les AESH&nbsp;&#x00BB;.&#x00B6;</p>"
    )
    assert ops(html) == [
        {
            "type": "redige",
            "cible": "l’alinéa 11",
            "apres": "II. – L’article est complété par les mots : « ainsi que pour les AESH ».",
        }
    ]
    html = (
        "<p>Substituer &#x00E0; l&#x2019;alin&#x00E9;a&nbsp;3 les deux alin&#x00E9;as suivants"
        "&nbsp;:</p><p>&#x00AB;&nbsp;<i>a)</i> La fin est supprim&#x00E9;e&nbsp;;</p>"
        "<p>&#x00AB;&nbsp;<i>b)</i> Une phrase est ajout&#x00E9;e.&nbsp;&#x00BB;</p>"
    )
    assert ops(html) == [
        {
            "type": "redige",
            "cible": "l’alinéa 3",
            "apres": "a) La fin est supprimée ;\nb) Une phrase est ajoutée.",
        }
    ]


def test_article_additionnel_an() -> None:
    html = (
        "<p>L&#x2019;article&nbsp;L.&nbsp;582&#x2011;1 du code de la s&#x00E9;curit&#x00E9;"
        " sociale est compl&#x00E9;t&#x00E9; par les mots&nbsp;: &#x00AB;&nbsp;ou du"
        " mineur&nbsp;&#x00BB;.</p>"
    )
    assert ops_additionnel(html) == [
        {
            "type": "insere",
            "cible": "Après l’article 2",
            "apres": (
                "L’article L. 582-1 du code de la sécurité sociale est complété par les mots :"
                " « ou du mineur »."
            ),
        }
    ]


def ops_additionnel(html: str) -> list[dict[str, str | None]]:
    return [o.model_dump(exclude_none=True) for o in operations(html, "Après l’article 2")]


def test_parties_numerotees_sans_tiret_senat() -> None:
    # Sénat : « I. Alinéa 6 », « III. Après le onzième alinéa », parties sans tiret.
    html = (
        "<p>I. Alinéa 6</p><p>Supprimer les mots&#160;:</p><p>Qui présente un intérêt,</p>"
        "<p>II. Alinéa 10</p><p>Supprimer cet alinéa</p>"
        "<p>III. Après le onzième alinéa</p><p>Insérer un alinéa ainsi rédigé&#160;:</p>"
        "<p>1° <i>bis</i> Le code est modifié.</p>"
    )
    assert ops(html) == [
        {"type": "supprime", "cible": "Alinéa 6", "avant": "Qui présente un intérêt,"},
        {"type": "supprime", "cible": "cet alinéa"},  # alinéa 10, posé par la ligne
        {
            "type": "insere",
            "cible": "Après le onzième alinéa",
            "apres": "1° bis Le code est modifié.",
        },
    ]


def test_seconde_partie_sans_tiret_n_est_pas_citee() -> None:
    html = (
        "<p>Alinéa 13</p><p>I. Remplacer cet alinéa par deux alinéas ainsi rédigés&#160;:</p>"
        "<p>5° L’article L. 512-7 est ainsi modifié&#160;:</p>"
        "<p>a) Au I, les mots sont modifiés ;</p>"
        "<p>II. Compléter cet article par un II ainsi rédigé&#160;:</p>"
        "<p>&#171; II. – Le 5° entre en vigueur. &#187;</p>"
    )
    assert [(o["type"], o.get("cible")) for o in ops(html)] == [
        ("redige", "cet alinéa"),
        ("insere", "cet article"),
    ]
