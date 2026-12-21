-- Part des dossiers promulgués depuis 1990 (fonds JORF complet) reliés à leur loi au JO.
-- Avertit sous 90 % : signe d'un format de NOR ou de numéro qui a changé dans une source.
{{ config(severity='warn') }}

with promulgues as (
    select count(*) as total, count(jorftext_id) as relies
    from {{ ref('dossier') }}
    where statut = 'promulgué' and date_promulgation >= date '1990-01-01'
)

select total, relies, round(100.0 * relies / total, 1) as taux
from promulgues
where total > 0 and relies < 0.9 * total
