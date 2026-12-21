-- Amendements mis aux voix par chaque scrutin public.
-- Sénat : la source donne les numéros (Dosleg amescr) ; parmi les amendements de ce numéro
-- dans le dossier, déposés avant le scrutin, on garde celui du texte le plus récent.
-- AN : aucun lien publié, les numéros sont lus dans l'objet (« l'amendement n° 5 de Mme X à
-- l'article 2… », « les amendements n° 1 de M. A et n° 102 de M. B… », « n° II-848 » en loi
-- de finances), avant la première préposition qui introduit la cible (à, après, avant, au) :
-- le n° de l'amendement sous-amendé n'est pas pris. Parmi les amendements de séance (organe
-- AN, ou l'assemblée elle-même en 14e législature) de ce numéro dans la législature, il faut
-- un indice : même dossier (objet ou ordre du jour de la séance) ou sort daté du jour du
-- scrutin ; on garde le seul candidat qui a le meilleur indice. Les « amendements identiques
-- suivants » ne sont pas numérotés dans l'objet : non reliés. En 14e législature, ni dossier
-- dans l'objet, ni ordre du jour, ni date de sort : le dossier vient du texte nommé dans
-- l'objet (int_an_scrutin_dossiers).
{{ config(materialized='table', indexes=[
    {'columns': ['scrutin_id']},
    {'columns': ['amendement_id']},
]) }}

with an_objets as (
    select scrutin_uid, legislature, date_scrutin,
        regexp_replace(titre, '\s(à|après|avant|au|aux)\s.*$', '') as objet
    from {{ ref('stg_an__scrutins') }}
    where titre ~* '^(l[''’]|les? )(sous-)?amendements?\M'
),

an_numeros as (
    select distinct o.scrutin_uid, o.legislature, o.date_scrutin, n.m[1]::int as numero
    from an_objets o,
        regexp_matches(o.objet, '(?:n\s?[°º]s?|nos)\.?\s*((?:(?:[IV]+-)?\d+\s*(?:\(?rect\.?\)?\s*)?(?:,\s*|et\s+)?)+)', 'gi') l(m),
        regexp_matches(l.m[1], '\d+', 'g') n(m)
),

an_dossiers as (
    select scrutin_uid, dossier_an_uid
    from {{ ref('stg_an__scrutins') }}
    where dossier_an_uid is not null
    union
    select s.scrutin_uid, sd.dossier_an_uid
    from {{ ref('stg_an__scrutins') }} s
    join {{ ref('stg_an__seance_dossiers') }} sd using (seance_uid)

    union
    select scrutin_uid, dossier_an_uid from {{ ref('int_an_scrutin_dossiers') }}
),

an_candidats as (
    select n.scrutin_uid, n.numero, a.amendement_uid,
        d.scrutin_uid is not null as meme_dossier,
        coalesce(a.date_sort = n.date_scrutin, false) as meme_jour
    from an_numeros n
    join {{ ref('stg_an__amendements') }} a
        on a.legislature = n.legislature and a.numero_ordre = n.numero
        and (a.organe_examen = 'AN' or a.organe_examen in (
            select organe_uid from {{ ref('stg_an__organes') }} where code_type = 'ASSEMBLEE'))
        and (a.date_depot is null or a.date_depot <= n.date_scrutin)
    left join {{ ref('stg_an__textes') }} t using (texte_uid)
    left join an_dossiers d on d.scrutin_uid = n.scrutin_uid and d.dossier_an_uid = t.dossier_an_uid
),

an_choix as (
    select *,
        rank() over w as rang,
        count(*) over (partition by scrutin_uid, numero, meme_dossier, meme_jour) as ex_aequo
    from an_candidats
    where meme_dossier or meme_jour
    window w as (partition by scrutin_uid, numero order by meme_dossier desc, meme_jour desc)
),

senat_candidats as (
    select s.scrutin_id, a.amendement_id,
        rank() over (partition by s.scrutin_id, m.amescrnum
                     order by a.session_annee desc nulls last, a.texte_id desc) as rang,
        count(*) over (partition by s.scrutin_id, m.amescrnum, a.session_annee, a.texte_id) as ex_aequo
    from {{ source('raw_senat', 'dosleg_amescr') }} m
    join {{ ref('stg_senat__scrutins') }} s
        on s.session_annee = m.sesann::int and s.numero = m.scrnum::int
    join {{ ref('stg_senat__amendements') }} a
        on a.senat_signet = s.senat_signet
        and upper(regexp_replace(a.numero, '\s+', '', 'g'))
            = upper(regexp_replace(trim(m.amescrnum::text), '\s+', '', 'g'))
        and (a.date_depot is null or a.date_depot <= s.date_scrutin)
)

select distinct 'an:' || scrutin_uid as scrutin_id, 'an:' || amendement_uid as amendement_id,
    case when meme_dossier then 'dossier' else 'date' end as indice
from an_choix
where rang = 1 and ex_aequo = 1

union all

select distinct 'senat:' || scrutin_id, 'senat:' || amendement_id, 'source'
from senat_candidats
where rang = 1 and ex_aequo = 1
