-- Étapes de la navette de chaque dossier : vues de l'AN (actes de premier niveau, dates
-- tirées de leurs sous-actes) et du Sénat (passages devant chaque assemblée).
{{ config(indexes=[
    {'columns': ['etape_id'], 'unique': true},
    {'columns': ['dossier_id']},
]) }}

-- Début : le dépôt, sinon le premier acte hors nomination (un rapporteur peut être nommé
-- avant le dépôt du texte, ex. budget). Fin : le dernier acte passé ; un acte daté dans le
-- futur (séance programmée) est une date prévue, pas une étape faite.
with an_dates as (
    select dossier_an_uid, etape_code,
           coalesce(min(date_acte) filter (where code_acte ~ '-DEPOT$'),
                    min(date_acte) filter (where code_acte !~ 'NOMIN' and date_acte <= current_date),
                    min(date_acte) filter (where date_acte <= current_date)) as date_debut,
           max(date_acte) filter (where date_acte <= current_date) as date_fin,
           min(date_acte) filter (where date_acte > current_date) as date_prevue,
           max(statut_conclusion) as statut
    from {{ ref('stg_an__actes') }}
    group by 1, 2
)

select
    'an:' || a.dossier_an_uid || ':' || a.acte_uid as etape_id, -- un acte peut être commun à deux dossiers
    d.dossier_id,
    'an'                                        as source,
    a.code_acte                                 as code,
    a.libelle,
    case
        when a.code_acte like 'AN%' then 'AN'
        when a.code_acte like 'SN%' then 'Sénat'
        when a.code_acte like 'CMP%' then 'CMP'
    end                                         as assemblee,
    dt.date_debut,
    dt.date_fin,
    dt.date_prevue,
    dt.statut
from {{ ref('stg_an__actes') }} a
join {{ ref('int_dossiers') }} d using (dossier_an_uid)
left join an_dates dt on dt.dossier_an_uid = a.dossier_an_uid and dt.etape_code = a.etape_code
where a.est_etape

union all

select
    'senat:' || l.lecass_id,
    d.dossier_id,
    'senat',
    l.lecture_code || '-' || l.assemblee,
    l.lecture_libelle,
    case l.assemblee when 'S' then 'Sénat' when 'A' then 'AN' when 'C' then 'CMP' when 'I' then 'CMP' else l.assemblee end,
    l.premiere_seance,
    l.derniere_seance,
    l.prochaine_seance,
    null
from {{ ref('stg_senat__lectures') }} l
join {{ ref('int_dossiers') }} d using (senat_signet)
