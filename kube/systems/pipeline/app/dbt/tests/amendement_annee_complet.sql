-- marts.amendement_annee compte tous les amendements datés : une ligne si les totaux divergent.
select t.n as agrege, a.n as amendements
from (select coalesce(sum(n), 0) as n from {{ ref('amendement_annee') }}) t
cross join (
    select count(*) as n from {{ ref('amendement') }} where date_depot is not null
) a
where t.n <> a.n
