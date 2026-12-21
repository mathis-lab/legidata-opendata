-- Loi promulguée de chaque dossier, telle que donnée par l'AN (acte PROM-PUB) ou le Sénat.
with an as (
    select distinct on (dossier_an_uid)
        dossier_an_uid, loi_numero, loi_nor, date_acte as date_promulgation
    from {{ ref('stg_an__actes') }}
    where code_acte = 'PROM-PUB' and (loi_numero is not null or loi_nor is not null)
    order by dossier_an_uid, date_acte desc nulls last
)

select
    d.dossier_id,
    coalesce(an.loi_numero, s.loi_numero)               as loi_numero,
    coalesce(an.loi_nor, s.loi_nor)                     as loi_nor,
    s.jorftext_id                                       as senat_jorftext_id,
    coalesce(an.date_promulgation, s.date_loi)          as date_promulgation
from {{ ref('int_dossiers') }} d
left join an using (dossier_an_uid)
left join {{ ref('stg_senat__dossiers') }} s using (senat_signet)
where coalesce(an.loi_numero, an.loi_nor, s.loi_numero, s.loi_nor, s.jorftext_id) is not null
