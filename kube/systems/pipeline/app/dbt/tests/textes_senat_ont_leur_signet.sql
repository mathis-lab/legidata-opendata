-- Part des versions du Sénat (depuis la session 2012) qui ont retrouvé leur signet Dosleg,
-- clé de leurs amendements et de leur page. Avertit sous 90 % : la règle numéro + session
-- ne tient plus.
{{ config(severity='warn') }}

with senat as (
    select count(*) as total, count(texte_cle) as relies
    from {{ ref('texte_version') }}
    where assemblee = 'Sénat' and date_version >= date '2012-10-01'
)

select total, relies, round(100.0 * relies / total, 1) as taux
from senat
where total > 0 and relies < 0.9 * total
