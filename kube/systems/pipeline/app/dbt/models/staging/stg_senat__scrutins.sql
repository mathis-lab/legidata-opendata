-- Scrutins publics du Sénat (Dosleg scr) et la lecture où ils ont eu lieu. date_seance.lecidt
-- porte l'identifiant d'un passage (lecass.lecassidt), pas d'une lecture. Décompte : celui
-- proclamé en séance (colonnes *sea), sinon celui après rectification. Les intitulés gardent
-- des caractères Windows-1252 mal convertis (U+0092 pour ’…) : remplacés.
-- Dosleg publie les votes (votsen) de quelques scrutins absents de scr (28 au 27/10/2026, dont
-- l'ensemble du PLF 2025, scrutin 2024-175) : ils sont gardés, décompte recalculé sur les
-- votes, sans date, intitulé ni dossier.
{{ config(materialized='table', indexes=[{'columns': ['scrutin_id'], 'unique': true}]) }}

select
    s.sesann::int || '-' || s.scrnum::int                       as scrutin_id,
    s.sesann::int                                               as session_annee,
    s.scrnum::int                                               as numero,
    {{ date_plausible('s.scrdat::date') }}                      as date_scrutin,
    nullif(trim(translate(s.scrint::text,
        chr(146) || chr(145) || chr(150) || chr(151) || chr(156) || chr(140) || chr(133),
        '’‘–—œŒ…')), '')                                        as intitule,
    coalesce(s.scrpousea, s.scrpou)::int                        as pour,
    coalesce(s.scrconsea, s.scrcon)::int                        as contre,
    coalesce(s.scrvotsea, s.scrvot)::int                        as votants,
    coalesce(s.scrsufsea, s.scrsuf)::int                        as exprimes,
    trim(la.lecassidt::text)                                    as lecass_id,
    lower(trim(l.signet::text))                                 as senat_signet
from {{ source('raw_senat', 'dosleg_scr') }} s
left join {{ source('raw_senat', 'dosleg_date_seance') }} ds on ds.code = s.code
left join {{ source('raw_senat', 'dosleg_lecass') }} la on trim(la.lecassidt::text) = trim(ds.lecidt::text)
left join {{ source('raw_senat', 'dosleg_lecture') }} lec on trim(lec.lecidt::text) = trim(la.lecidt::text)
left join {{ source('raw_senat', 'dosleg_loi') }} l on trim(l.loicod::text) = trim(lec.loicod::text)

union all

select
    v.sesann::int || '-' || v.scrnum::int,
    v.sesann::int,
    v.scrnum::int,
    null::date,
    null,
    count(*) filter (where trim(p.posvotlib::text) = 'pour')::int,
    count(*) filter (where trim(p.posvotlib::text) = 'contre')::int,
    count(*) filter (where trim(p.posvotlib::text) in ('pour', 'contre', 'abstention'))::int,
    count(*) filter (where trim(p.posvotlib::text) in ('pour', 'contre'))::int,
    null,
    null
from {{ source('raw_senat', 'dosleg_votsen') }} v
left join {{ source('raw_senat', 'dosleg_posvot') }} p on trim(p.posvotcod::text) = trim(v.posvotcod::text)
where not exists (
    select 1 from {{ source('raw_senat', 'dosleg_scr') }} s
    where s.sesann = v.sesann and s.scrnum = v.scrnum)
group by v.sesann, v.scrnum
