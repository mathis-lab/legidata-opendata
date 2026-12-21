-- Amendements des deux assemblées : sort, auteur, groupe, division visée et texte (dispositif
-- et exposé en HTML, tels que publiés). Pas de votes nominatifs en commission.
{{ config(indexes=[
    {'columns': ['amendement_id'], 'unique': true},
    {'columns': ['dossier_id', 'assemblee', 'ordre']},
    {'columns': ['parent_id']},
]) }}

-- Dernière décision de séance de l'AN sur chaque dossier : un amendement AN resté sans sort
-- (état « En traitement », « A discuter »…) et déposé avant elle n'a jamais été examiné
-- (motion de rejet adoptée, 49.3, texte retiré de l'ordre du jour…).
with an_decisions as (
    select dossier_an_uid, max(date_acte) as derniere
    from {{ ref('stg_an__actes') }}
    where type_acte = 'Decision_Type' and code_acte like 'AN%' and date_acte <= current_date
    group by 1
)

select
    'an:' || a.amendement_uid                   as amendement_id,
    d.dossier_id,
    'AN'                                        as assemblee,
    a.numero,
    a.numero_ordre                              as ordre,
    a.organe_examen,
    a.date_depot,
    a.date_sort,
    case when a.sort is null and a.etat is not null and a.date_depot <= dec.derniere
         then 'Non examiné' else coalesce(a.sort, a.etat) end as sort,
    a.auteur_type,
    a.auteur_ref,
    coalesce(nullif(trim(concat_ws(' ', ac.civilite, ac.prenom, ac.nom)), ''), a.signataires) as auteur,
    a.signataires,
    a.groupe_ref,
    coalesce(g.libelle_abrege, g.libelle)       as groupe,
    g.libelle                                   as groupe_libelle,
    {{ division_lisible("a.division") }} as division,
    case a.position when 'A' then null else lower(a.position) end as position,
    {{ alinea_vise("a.dispositif") }}            as alinea,
    null::text                                  as avis_commission,
    null::text                                  as avis_gouvernement,
    'an:' || a.parent_uid                       as parent_id,
    a.dispositif,
    a.expose,
    null::text                                  as url,
    a.texte_uid                                 as texte_cle
from {{ ref('stg_an__amendements') }} a
left join {{ ref('stg_an__textes') }} t using (texte_uid)
left join {{ ref('int_dossiers') }} d on d.dossier_an_uid = t.dossier_an_uid
left join {{ ref('stg_an__acteurs') }} ac on ac.acteur_uid = a.auteur_ref
left join {{ ref('stg_an__organes') }} g on g.organe_uid = a.groupe_ref
left join an_decisions dec on dec.dossier_an_uid = t.dossier_an_uid

union all

select
    'senat:' || s.amendement_id,
    d.dossier_id,
    'Sénat',
    s.numero,
    s.numero_ordre,
    s.sort_niveau,
    s.date_depot,
    null,
    s.sort,
    null,
    null,
    s.auteur,
    null,
    null,
    s.groupe,
    s.groupe,
    {{ division_lisible("s.division") }},
    null,
    coalesce(s.alinea, {{ alinea_vise("s.dispositif") }}),
    s.avis_commission,
    s.avis_gouvernement,
    null,
    s.dispositif,
    s.objet,
    -- Page de l'amendement sur senat.fr : session du dépôt du texte, numéro du texte.
    case when s.session_annee is not null and s.texte_numero is not null and s.numero is not null then
        'https://www.senat.fr/amendements/'
        || case when s.numero like 'COM-%' then 'commissions/' else '' end
        || s.session_annee || '-' || (s.session_annee + 1) || '/' || s.texte_numero
        || '/Amdt_' || s.numero || '.html'
    end,
    s.texte_cle
from {{ ref('stg_senat__amendements') }} s
left join {{ ref('int_dossiers') }} d using (senat_signet)
