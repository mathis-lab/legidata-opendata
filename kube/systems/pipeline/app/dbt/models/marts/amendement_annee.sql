-- Amendements déposés par année et par assemblée, pré-agrégés pour l'accueil (/api/stats) :
-- compter marts.amendement à chaque visite parcourt toute la table (~1,3 s en prod).
select
    extract(year from date_depot)::int            as annee,
    assemblee,
    count(*)                                      as n,
    count(*) filter (where sort ~* '^adopt')      as adoptes
from {{ ref('amendement') }}
where date_depot is not null
group by 1, 2
