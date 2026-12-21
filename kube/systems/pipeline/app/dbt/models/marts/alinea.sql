-- Texte des articles amendés, alinéa par alinéa, tel que la page du texte le publie
-- (www.assemblee-nationale.fr, www.senat.fr). Un amendement s'y rattache par
-- (assemblee, texte_cle, division = article, alinea).
{{ config(indexes=[
    {'columns': ['assemblee', 'texte_cle', 'article', 'alinea'], 'unique': true},
]) }}

select
    case a.assemblee when 'an' then 'AN' else 'Sénat' end as assemblee,
    a.cle                                                 as texte_cle,
    a.article,
    a.article_ordre,
    a.alinea,
    a.texte,
    p.url
from {{ ref('int_textes__alineas') }} a
join {{ source('raw_textes', 'page') }} p on p.assemblee = a.assemblee and p.cle = a.cle
