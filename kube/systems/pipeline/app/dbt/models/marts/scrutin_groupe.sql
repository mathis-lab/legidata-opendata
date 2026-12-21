-- Groupes à chaque scrutin public : effectif et position majoritaire, pour dessiner
-- l'hémicycle (un siège par membre, absents compris). AN : publiés par groupe ; Sénat :
-- tous les sénateurs figurent dans les votes, l'effectif est leur nombre par groupe.
{{ config(indexes=[{'columns': ['scrutin_id']}]) }}

select
    'an:' || s.scrutin_uid                      as scrutin_id,
    coalesce(g.libelle_abrege, g.libelle)       as groupe,
    s.membres,
    case s.position_majoritaire
        when 'nonVotant' then 'non-votant' when 'abstention' then 'abstention'
        else s.position_majoritaire end         as position_majoritaire
from {{ ref('stg_an__scrutin_groupes') }} s
left join {{ ref('stg_an__organes') }} g on g.organe_uid = s.groupe_uid

union all

select scrutin_id, groupe, count(*)::int, mode() within group (order by position)
from {{ ref('vote') }}
where assemblee = 'Sénat'
group by 1, 2
