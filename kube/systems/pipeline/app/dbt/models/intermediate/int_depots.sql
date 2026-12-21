-- Première assemblée saisie de chaque dossier : celle du premier dépôt (AN), sinon le premier
-- passage Dosleg. Un projet ou une proposition commence dans l'assemblée où il est déposé.
with an as (
    select distinct on (dossier_an_uid)
        dossier_an_uid,
        case when code_acte like 'SN%' then 'Sénat' else 'AN' end as assemblee,
        date_acte
    from {{ ref('stg_an__actes') }}
    where code_acte ~ '^(AN|SN)1-DEPOT$'
    order by dossier_an_uid, date_acte nulls last, code_acte
),

senat as (
    select distinct on (senat_signet)
        senat_signet,
        case assemblee when 'S' then 'Sénat' when 'A' then 'AN' end as assemblee
    from {{ ref('stg_senat__lectures') }}
    where assemblee in ('S', 'A')
    order by senat_signet, lecture_ordre nulls last, ordre_assemblee nulls last
)

select d.dossier_id, coalesce(an.assemblee, s.assemblee) as assemblee, an.date_acte as date_depot
from {{ ref('int_dossiers') }} d
left join an using (dossier_an_uid)
left join senat s using (senat_signet)
where coalesce(an.assemblee, s.assemblee) is not null
