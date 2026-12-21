-- Actes datés de la navette vue de l'AN, rattachés à leur étape de premier niveau (etape_id
-- de marts.etape) : dépôt, renvoi en commission, nomination des rapporteurs, rapport,
-- procédure accélérée, séance, décision… Les nœuds de regroupement (Etape_Type) sont omis.
{{ config(indexes=[
    {'columns': ['acte_id'], 'unique': true},
    {'columns': ['dossier_id']},
]) }}

with etapes as (
    select distinct on (dossier_an_uid, code_acte) dossier_an_uid, code_acte, acte_uid
    from {{ ref('stg_an__actes') }}
    where est_etape
    order by dossier_an_uid, code_acte, acte_uid
),

noms as (
    select a.dossier_an_uid, a.acte_uid,
        string_agg(nullif(trim(concat_ws(' ', ac.civilite, ac.prenom, ac.nom)), ''), ', ' order by u.ordre) as rapporteurs
    from {{ ref('stg_an__actes') }} a
    cross join lateral unnest(a.rapporteurs) with ordinality u(acteur_uid, ordre)
    left join {{ ref('stg_an__acteurs') }} ac on ac.acteur_uid = u.acteur_uid
    group by 1, 2
)

select
    'an:' || a.dossier_an_uid || ':' || a.acte_uid      as acte_id,
    d.dossier_id,
    'an:' || e.dossier_an_uid || ':' || e.acte_uid      as etape_id,
    a.code_acte                                         as code,
    a.libelle,
    a.date_acte,
    o.libelle                                           as organe,
    a.statut_conclusion                                 as statut,
    a.texte_ref,
    -- n° du document (PIONSNR5S479BTC0645 → 645, RAPPANR5L17B3220 → 3220)
    substring(a.texte_ref from '(\d+)$')::bigint::text  as texte_numero,
    n.rapporteurs
from {{ ref('stg_an__actes') }} a
join {{ ref('int_dossiers') }} d using (dossier_an_uid)
join etapes e on e.dossier_an_uid = a.dossier_an_uid and e.code_acte = a.etape_code
left join {{ ref('stg_an__organes') }} o on o.organe_uid = a.organe_ref
left join noms n on n.dossier_an_uid = a.dossier_an_uid and n.acte_uid = a.acte_uid
where not a.est_etape and a.type_acte is distinct from 'Etape_Type'
