-- Blocs des pages de textes (AN et Sénat), avec ce que leur texte dit d'eux : titre d'article,
-- coupure (titre, chapitre… ou fin du dispositif), mention entre parenthèses, pastille.
-- Un bloc de titre ou de coupure n'est reconnu que s'il est seul dans son bloc : « Le chapitre II
-- est ainsi modifié » reste un alinéa.
select
    b.assemblee,
    b.cle,
    b.ordre,
    b.balise,
    b.classe,
    b.pastille,
    b.texte,
    -- « Article 1er », « Article premier. », « Article 3 bis A (nouveau) », « Article unique » ;
    -- « Articles 2 et 3 » (regroupés, supprimés) est un titre sans article.
    length(b.texte) < 90
        and b.texte ~* '^articles?\s+(premier|unique|liminaire|\d+)\s*(er)?((\s+[a-z]{1,12}){0,4})\s*(\(.*\))?\s*\.?$'
        as est_titre,
    case when length(b.texte) < 90 and b.texte ~* '^article\s' then
        {{ division_lisible("regexp_replace(regexp_replace(b.texte, '\\s*\\(.*\\)\\s*$', ''), '\\.$', '')") }}
    end as article,
    (length(b.texte) < 200 and b.texte ~* '^(titre|chapitre|section|sous-section|paragraphe|livre|partie)\s+(([ivxlc]+|\d+)(er)?|premier|unique|préliminaire)\M')
        or b.texte ~* '^(annexes?|état [a-z])\s*$'
        or b.texte ~ '^(Délibéré en séance publique|Fait à |© Assemblée nationale|Les thèmes associés|Page mise à jour le)'
        or b.texte ~ '^\(\[\d+\]\)'  -- notes de bas de page (AN)
        or (b.balise = 'li' and b.texte in ('Facebook', 'Twitter', 'X', 'LinkedIn', 'E-mail'))
        as est_coupure,
    -- « (Non modifié) », « (Supprimé) », « Supprimé » : état de l'article, pas un alinéa.
    length(b.texte) < 60
        and (b.texte ~ '^\(.*\)\.?$' or b.texte ~* '^(supprimé|non modifié|conforme)\.?$')
        as est_mention,
    -- Sénat : la pastille (glyphe d'une police à numéros, zone privée Unicode) est un bloc à
    -- part, avant le texte de l'alinéa.
    b.pastille is not null and b.texte ~ '^[\uE000-\uF8FF\s]*$' as est_pastille
from {{ source('raw_textes', 'bloc') }} b
