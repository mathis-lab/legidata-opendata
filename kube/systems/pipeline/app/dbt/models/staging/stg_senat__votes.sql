-- Votes des sénateurs à chaque scrutin public (Dosleg votsen) : position, statut (congé,
-- président de séance, membre du Gouvernement…), délégation.
{{ config(materialized='table', indexes=[
    {'columns': ['scrutin_id']},
    {'columns': ['senmat']},
]) }}

select
    v.sesann::int || '-' || v.scrnum::int                       as scrutin_id,
    trim(v.senmat::text)                                        as senmat,
    trim(p.posvotlib::text)                                     as position,
    case when trim(v.stavotidt::text) <> '0' then trim(st.stavotlib::text) end as statut,
    case when trim(v.titsencod::text) <> '0' then trim(t.titsenlib::text) end as fonction,
    nullif(trim(v.senmatdel::text), '')                         as delegue_par
from {{ source('raw_senat', 'dosleg_votsen') }} v
left join {{ source('raw_senat', 'dosleg_posvot') }} p on trim(p.posvotcod::text) = trim(v.posvotcod::text)
left join {{ source('raw_senat', 'dosleg_stavot') }} st on trim(st.stavotidt::text) = trim(v.stavotidt::text)
left join {{ source('raw_senat', 'dosleg_titsen') }} t on trim(t.titsencod::text) = trim(v.titsencod::text)
