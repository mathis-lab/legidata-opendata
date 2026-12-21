-- Loi publiée au JO (JORFTEXT) ↔ dossier parlementaire : par NOR, sinon par numéro de loi,
-- sinon par le JORFTEXT cité par le Sénat. Un dossier et une loi au plus de chaque côté.
with candidats as (
    select p.dossier_id, j.jorftext_id, 1 as priorite, 'nor' as methode
    from {{ ref('int_promulgations') }} p
    join {{ ref('stg_dila__jorf_lois') }} j on j.nor = p.loi_nor

    union all

    select p.dossier_id, j.jorftext_id, 2, 'numero'
    from {{ ref('int_promulgations') }} p
    join {{ ref('stg_dila__jorf_lois') }} j on j.loi_numero = p.loi_numero

    union all

    select p.dossier_id, p.senat_jorftext_id, 3, 'jorftext_senat'
    from {{ ref('int_promulgations') }} p
    join {{ ref('stg_dila__jorf_lois') }} j on j.jorftext_id = p.senat_jorftext_id
),

meilleurs as (
    select distinct on (dossier_id) dossier_id, jorftext_id, methode, priorite
    from candidats
    order by dossier_id, priorite, jorftext_id
)

select distinct on (jorftext_id) dossier_id, jorftext_id, methode
from meilleurs
order by jorftext_id, priorite, dossier_id
