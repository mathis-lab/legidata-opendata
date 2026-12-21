-- Part des amendements qui citent un alinéa d'un texte archivé et retrouvent cet alinéa dans
-- marts.alinea. Avertit sous 60 % : découpage des pages ou numérotation à revoir.
{{ config(severity='warn') }}

with cibles as (
    select a.amendement_id, l.texte is not null as relie
    from {{ ref('amendement') }} a
    join {{ source('raw_textes', 'page') }} p
        on p.cle = a.texte_cle and p.assemblee = case a.assemblee when 'AN' then 'an' else 'senat' end
    left join {{ ref('alinea') }} l
        on l.assemblee = a.assemblee and l.texte_cle = a.texte_cle
        and l.article = a.division and l.alinea = a.alinea
    where a.alinea is not null and a.division is not null
)

select count(*) as total, count(*) filter (where relie) as relies
from cibles
having count(*) > 0 and count(*) filter (where relie) < 0.6 * count(*)
