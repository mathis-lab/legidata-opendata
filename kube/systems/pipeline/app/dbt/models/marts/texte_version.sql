-- Versions officielles du texte d'un dossier de loi, dans l'ordre de la navette : déposé,
-- transmis, texte de commission, texte adopté (« tags » du git de la loi), puis la loi publiée
-- au JO. Source : les documents de l'AN, qui listent aussi ceux du Sénat depuis la 14e
-- législature ; un texte du Sénat reçoit son signet Dosleg (ppl24-108, tas24-041), clé de ses
-- amendements et de sa page archivée.
-- Lecture d'un texte : l'acte AN qui le cite ; un texte de commission reprend celle du rapport
-- de même numéro, sinon celle du texte qui le précède. Le parent est la version précédente du
-- dossier : la navette est une suite, la CMP publie le même texte dans les deux assemblées.
{{ config(materialized='table', indexes=[
    {'columns': ['version_id'], 'unique': true},
    {'columns': ['dossier_id', 'rang']},
    {'columns': ['assemblee', 'texte_cle']},
]) }}

with textes as (
    select
        t.texte_uid,
        t.dossier_an_uid,
        t.famille,
        t.date_depot,
        substring(t.texte_uid from '(BTC|BTA|B)\d+$')         as genre,
        substring(t.texte_uid from '(\d+)$')::int             as numero,
        case when t.texte_uid ~ '^[A-Z]{4}SN' then 'Sénat' else 'AN' end as assemblee
    from {{ ref('stg_an__textes') }} t
    where t.denomination ~* '\mloi\M'
      and t.texte_uid ~ '(BTC|BTA|B)\d+$'  -- TAP : texte adopté provisoire, doublon du TA
),

actes as (
    select distinct on (texte_ref) texte_ref, etape_code, date_acte, statut_conclusion
    from {{ ref('stg_an__actes') }}
    where texte_ref is not null
    order by texte_ref, date_acte nulls last
),

dates as (
    select
        t.*,
        coalesce(a.etape_code, r.etape_code)               as lecture_acte,
        coalesce(a.date_acte, r.date_acte, t.date_depot)    as date_version,
        a.statut_conclusion                                 as statut
    from textes t
    left join actes a on a.texte_ref = t.texte_uid
    left join actes r on t.genre = 'BTC' and r.texte_ref = regexp_replace(
        regexp_replace(t.texte_uid, '^[A-Z]{4}', 'RAPP'), 'BTC(\d+)$', 'B\1')
),

-- Signet Sénat : même numéro, même session (octobre → septembre), « tas » pour un texte adopté.
senat as (
    select
        sesann::int                                          as session,
        texnum::int                                          as numero,
        trim(split_part(texurl, '.html', 1))                 as signet
    from {{ source('raw_senat', 'dosleg_texte') }}
    where texurl ~ '^\s*(ppl|pjl|ppr|tas)\d'
),

cles as (
    select
        d.*,
        case when d.assemblee = 'AN' then d.texte_uid else min(s.signet) end as texte_cle
    from dates d
    left join senat s
        on d.assemblee = 'Sénat'
        and s.numero = d.numero
        and s.session = extract(year from d.date_version - interval '9 months')::int
        and (s.signet like 'tas%') = (d.genre = 'BTA')
    group by d.texte_uid, d.dossier_an_uid, d.famille, d.date_depot, d.genre, d.numero,
        d.assemblee, d.lecture_acte, d.date_version, d.statut
),

versions as (
    select
        c.assemblee || ':' || c.texte_uid                    as version_id,
        i.dossier_id,
        c.assemblee,
        c.texte_uid,
        c.texte_cle,
        case c.genre
            when 'BTC' then 'commission'
            when 'BTA' then 'adopté'
            else case when c.famille ilike '%navette%' then 'transmis' else 'déposé' end
        end                                                  as nature,
        c.lecture_acte,
        c.date_version,
        c.statut,
        -- Le même jour : adoption avant transmission à l'autre assemblée.
        case
            when c.genre = 'BTC' then 1
            when c.genre = 'BTA' then 2
            when c.famille ilike '%navette%' then 3
            else 0
        end                                                  as ordre_nature
    from cles c
    join {{ ref('int_dossiers') }} i using (dossier_an_uid)

    union all

    -- La loi publiée au JO : dernière version, celle que la DILA consolide ensuite dans LEGI.
    select
        'JO:' || l.jorftext_id,
        l.dossier_id,
        'JO',
        l.jorftext_id,
        l.jorftext_id,
        'promulgué',
        'PROM',
        l.date_publication,
        null,
        4
    from {{ ref('loi') }} l
    where l.dossier_id is not null
),

ordonnees as (
    select
        v.*,
        row_number() over (
            partition by v.dossier_id
            order by v.date_version nulls last, v.ordre_nature, v.texte_uid
        ) as rang
    from versions v
),

-- Lecture manquante (texte de commission du Sénat) : celle de la dernière version qui en a une.
groupes as (
    select
        o.*,
        count(o.lecture_acte) over (partition by o.dossier_id order by o.rang) as groupe_lecture
    from ordonnees o
)

select
    g.version_id,
    g.dossier_id,
    g.rang,
    lag(g.version_id) over (partition by g.dossier_id order by g.rang) as parent_version_id,
    g.assemblee,
    first_value(g.lecture_acte) over (
        partition by g.dossier_id, g.groupe_lecture order by g.rang
    )                                                        as lecture,
    g.nature,
    g.statut,
    g.texte_uid,
    g.texte_cle,
    g.date_version,
    p.url,
    p.cle is not null                                        as archive
from groupes g
left join {{ source('raw_textes', 'page') }} p
    on p.cle = g.texte_cle and p.assemblee = case g.assemblee when 'AN' then 'an' else 'senat' end
