-- Scrutins publics des deux assemblées : objet, sort, décompte, dossier. objet_type range
-- l'objet (amendement, article, ensemble d'un texte, motion, autre) d'après son intitulé.
-- Dossier AN : celui de l'objet (17e législature), sinon celui des amendements reliés, sinon
-- le texte nommé dans l'objet (int_an_scrutin_dossiers), sinon le seul dossier à l'ordre du
-- jour de la séance.
{{ config(indexes=[
    {'columns': ['scrutin_id'], 'unique': true},
    {'columns': ['dossier_id', 'date_scrutin']},
]) }}

with an_dossier_amendements as (
    select l.scrutin_id, min(a.dossier_id) as dossier_id
    from {{ ref('int_scrutin_amendements') }} l
    join {{ ref('amendement') }} a using (amendement_id)
    where l.scrutin_id like 'an:%' and a.dossier_id is not null
    group by 1
    having count(distinct a.dossier_id) = 1
),

an_dossier_seance as (
    select s.scrutin_uid, min(d.dossier_id) as dossier_id
    from {{ ref('stg_an__scrutins') }} s
    join {{ ref('stg_an__seance_dossiers') }} sd using (seance_uid)
    join {{ ref('int_dossiers') }} d on d.dossier_an_uid = sd.dossier_an_uid
    group by 1
    having count(distinct d.dossier_id) = 1
),

senat_abstentions as (
    select scrutin_id, count(*) filter (where position = 'abstention') as abstentions
    from {{ ref('stg_senat__votes') }}
    group by 1
),

scrutins as (
    select
        'an:' || s.scrutin_uid                      as scrutin_id,
        'AN'                                        as assemblee,
        s.legislature,
        null::int                                   as session_annee,
        s.numero,
        s.date_scrutin,
        s.titre,
        s.type_vote,
        case s.sort when 'adopté' then 'adopté' when 'rejeté' then 'rejeté' end as sort,
        s.mode,
        s.votants,
        s.exprimes,
        s.pour,
        s.contre,
        s.abstentions,
        coalesce(d.dossier_id, da.dossier_id, dt.dossier_id, ds.dossier_id) as dossier_id,
        'https://www.assemblee-nationale.fr/dyn/' || s.legislature || '/scrutins/' || s.numero as url
    from {{ ref('stg_an__scrutins') }} s
    left join {{ ref('int_dossiers') }} d on d.dossier_an_uid = s.dossier_an_uid
    left join an_dossier_amendements da on da.scrutin_id = 'an:' || s.scrutin_uid
    left join {{ ref('int_an_scrutin_dossiers') }} st on st.scrutin_uid = s.scrutin_uid
    left join {{ ref('int_dossiers') }} dt on dt.dossier_an_uid = st.dossier_an_uid
    left join an_dossier_seance ds on ds.scrutin_uid = s.scrutin_uid

    union all

    select
        'senat:' || s.scrutin_id,
        'Sénat',
        null,
        s.session_annee,
        s.numero,
        s.date_scrutin,
        -- « sur l'amendement n° 12… » → « l'amendement n° 12… », comme à l'AN.
        regexp_replace(s.intitule, '^sur\s+', ''),
        'scrutin public',
        -- Majorité absolue des suffrages exprimés : plus de pour que de contre.
        case when s.pour is null or s.contre is null then null
             when s.pour > s.contre then 'adopté' else 'rejeté' end,
        'nominatif',
        s.votants,
        s.exprimes,
        s.pour,
        s.contre,
        ab.abstentions,
        d.dossier_id,
        'https://www.senat.fr/scrutin-public/' || s.session_annee || '/scr' || s.session_annee
            || '-' || s.numero || '.html'
    from {{ ref('stg_senat__scrutins') }} s
    left join {{ ref('int_dossiers') }} d using (senat_signet)
    left join senat_abstentions ab using (scrutin_id)
)

select
    scrutins.*,
    case
        when titre ~* '^(l[''’]|les? )(sous-)?amendements?\M' then 'amendement'
        when titre ~* '^l[''’]ensemble\M' then 'ensemble'
        when titre ~* '^(l[''’]|les )articles?\M' then 'article'
        when titre ~* '^(la |les )?motions?\M' then 'motion'
        else 'autre'
    end as objet_type
from scrutins
