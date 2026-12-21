-- Part des scrutins sur un amendement reliés à au moins un amendement, par assemblée, là où
-- les amendements sont en base (même législature AN, même session Sénat). Avertit sous 80 % :
-- lecture de l'objet AN ou correspondance des numéros Sénat à revoir.
{{ config(severity='warn') }}

with cibles as (
    select s.assemblee, exists (
        select 1 from {{ ref('scrutin_amendement') }} l where l.scrutin_id = s.scrutin_id
    ) as relie
    from {{ ref('scrutin') }} s
    where s.objet_type = 'amendement'
      and exists (
        select 1 from {{ ref('amendement') }} a
        where a.dossier_id = s.dossier_id and a.assemblee = s.assemblee)
)

select assemblee, count(*) as total, count(*) filter (where relie) as relies
from cibles
group by 1
having count(*) filter (where relie) < 0.8 * count(*)
