-- Auteurs et rapporteurs des dossiers, d'après Dosleg : `ecr` relie chaque document à ses
-- écrivains. Texte déposé (au Sénat ou à l'AN) : signataire o = auteur, n = cosignataire
-- (« et plusieurs de leurs collègues »). Rapport législatif au fond (LEGIS, GENER) ou avis
-- (AVISL) d'un passage : ses rapporteurs. typaut dit sénateur, député, ministre…
with passages as (
    select trim(a.lecassidt::text) as lecass_id, lower(trim(l.signet::text)) as senat_signet,
        case trim(a.codass::text) when 'S' then 'Sénat' when 'A' then 'AN' else 'CMP' end as assemblee
    from {{ source('raw_senat', 'dosleg_lecass') }} a
    join {{ source('raw_senat', 'dosleg_lecture') }} lec on trim(lec.lecidt::text) = trim(a.lecidt::text)
    join {{ source('raw_senat', 'dosleg_loi') }} l on trim(l.loicod::text) = trim(lec.loicod::text)
),

ecrits as (
    -- 1 déposé au Sénat, 4 déposé à l'Assemblée nationale (dosleg_oritxt)
    select p.senat_signet, p.assemblee, e.autcod, e.ecrnumtri,
        case when trim(e.signataire::text) = 'n' then 'cosignataire' else 'auteur' end as role,
        'texte n° ' || t.texnum as document
    from {{ source('raw_senat', 'dosleg_texte') }} t
    join passages p on p.lecass_id = trim(t.lecassidt::text)
    join {{ source('raw_senat', 'dosleg_ecr') }} e
        on trim(e.texcod::text) = trim(t.texcod::text) and trim(e.typedoc::text) = 'T'
    where trim(t.oritxtcod::text) in ('1', '4')

    union all

    select p.senat_signet, p.assemblee, e.autcod, e.ecrnumtri,
        case trim(r.coddenrap::text) when 'AVISL' then 'rapporteur pour avis' else 'rapporteur' end,
        'rapport n° ' || r.rapnum
    from {{ source('raw_senat', 'dosleg_lecassrap') }} lr
    join passages p on p.lecass_id = trim(lr.lecassidt::text)
    join {{ source('raw_senat', 'dosleg_rap') }} r on trim(r.rapcod::text) = trim(lr.rapcod::text)
    join {{ source('raw_senat', 'dosleg_ecr') }} e
        on trim(e.rapcod::text) = trim(r.rapcod::text) and trim(e.typedoc::text) = 'R'
    where trim(r.coddenrap::text) in ('LEGIS', 'GENER', 'AVISL')
)

select distinct on (x.senat_signet, x.role, x.assemblee, trim(x.autcod::text))
    x.senat_signet,
    x.assemblee,
    x.role,
    x.ecrnumtri                                                   as ordre,
    nullif(trim(q.quaabr::text), '')                              as civilite,
    nullif(trim(concat_ws(' ', trim(au.prenom::text), {{ nom_propre('au.nomuse') }})), '') as nom,
    nullif(trim(ta.typautlib::text), '')                          as qualite,
    nullif(trim(au.autfct::text), '')                             as fonction,
    x.document
from ecrits x
join {{ source('raw_senat', 'dosleg_auteur') }} au on trim(au.autcod::text) = trim(x.autcod::text)
left join {{ source('raw_senat', 'dosleg_qua') }} q on trim(q.quacod::text) = trim(au.quacod::text)
left join {{ source('raw_senat', 'dosleg_typaut') }} ta on trim(ta.typautcod::text) = trim(au.typautcod::text)
order by x.senat_signet, x.role, x.assemblee, trim(x.autcod::text), x.ecrnumtri
