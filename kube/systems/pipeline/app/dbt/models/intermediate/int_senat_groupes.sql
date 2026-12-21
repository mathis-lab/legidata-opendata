-- Groupe politique de chaque sénateur dans le temps. Ameli ne date pas les appartenances,
-- mais chaque signature d'amendement (amdsen) garde le groupe du signataire au jour du dépôt :
-- les signatures successives d'un même groupe forment une période, qui court jusqu'à la
-- première signature sous un autre groupe. La première période remonte sans limite, la
-- dernière court jusqu'à aujourd'hui. Un sénateur qui n'a jamais signé n'a pas de période :
-- vote.sql prend alors son groupe actuel (stg_senat__senateurs).
{{ config(materialized='table', indexes=[{'columns': ['senmat']}]) }}

with signatures as (
    select trim(s.mat::text) as senmat, a.datdep::date as jour, sig.grpid, count(*) as n
    from {{ source('raw_senat', 'ameli_amdsen') }} sig
    join {{ source('raw_senat', 'ameli_amd') }} a on a.id = sig.amdid
    join {{ source('raw_senat', 'ameli_sen_ameli') }} s on s.entid = sig.senid
    where sig.grpid is not null and a.datdep is not null and nullif(trim(s.mat::text), '') is not null
    group by 1, 2, 3
),

-- Un groupe par jour : celui du plus grand nombre de signatures.
jours as (
    select distinct on (senmat, jour) senmat, jour, grpid
    from signatures
    order by senmat, jour, n desc, grpid
),

ruptures as (
    select *,
        case when grpid is distinct from lag(grpid) over w then 1 else 0 end as change
    from jours
    window w as (partition by senmat order by jour)
),

periodes as (
    select senmat, grpid, min(jour) as debut
    from (
        select *, sum(change) over (partition by senmat order by jour) as periode
        from ruptures
    ) p
    group by senmat, grpid, periode
)

select
    p.senmat,
    nullif(trim(g.libcou::text), '')                            as groupe,
    case when lag(p.debut) over w is null then date '-infinity' else p.debut end as debut,
    coalesce(lead(p.debut) over w, date 'infinity')             as fin
from periodes p
left join {{ source('raw_senat', 'ameli_grppol_ameli') }} g on g.entid = p.grpid
window w as (partition by p.senmat order by p.debut)
