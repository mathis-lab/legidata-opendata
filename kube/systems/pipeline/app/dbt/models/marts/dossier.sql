-- Dossiers législatifs unifiés AN + Sénat : tout ce qui a été déposé, voté ou non.
{{ config(indexes=[
    {'columns': ['dossier_id'], 'unique': true},
    {'columns': ['dossier_an_uid']},
    {'columns': ['senat_signet']},
    {'columns': ['jorftext_id']},
]) }}

{#- Nature du texte, qui décide de son parcours possible :
    loi        : projet ou proposition de loi (ordinaire, organique, constitutionnelle, de
                 finances…), traité à ratifier ; navette entre les deux chambres, promulgation ;
    résolution : avis ou décision d'UNE assemblée (art. 34-1 et 88-4 de la Constitution,
                 règlement intérieur, création d'une commission d'enquête, Haute Cour) ; ni
                 navette ni promulgation ;
    autre      : contrôle et procédures sans texte normatif (rapports, missions, pétitions,
                 motions de censure, immunités, motion référendaire…).
    Le type Sénat (Dosleg) prime ; « commission d'enquête » y désigne la proposition de
    résolution qui la crée, alors que le dossier AN du même nom porte ses travaux. -#}
{%- set type_texte = "coalesce(s.type_libelle, an.procedure_libelle)" %}
{%- set nature -%}
    case
        when {{ type_texte }} ~* '(loi|ratification|convention)' then 'loi'
        when {{ type_texte }} ~* '(résolution|r[eéè]glement|responsabilité pénale)'
             or s.type_libelle ~* '^commission d''enquête' then 'résolution'
        else 'autre'
    end
{%- endset %}

-- Dates du parcours : actes AN et séances Sénat (un dossier Sénat seul n'a que les secondes).
-- Début : premier dépôt, sinon premier acte hors nomination ; fin : dernier acte passé ;
-- date_prevue : prochaine séance programmée (acte AN ou séance Sénat datés dans le futur).
with an_dates as (
    select dossier_an_uid,
        coalesce(min(date_acte) filter (where code_acte ~ '-DEPOT$'),
                 min(date_acte) filter (where code_acte !~ 'NOMIN' and date_acte <= current_date),
                 min(date_acte) filter (where date_acte <= current_date)) as debut,
        max(date_acte) filter (where date_acte <= current_date) as fin,
        min(date_acte) filter (where date_acte > current_date) as prevue
    from {{ ref('stg_an__actes') }}
    group by 1
),

-- Issue vue de l'AN : retrait, et dernière décision de séance (adopté, rejeté…).
an_issue as (
    select
        dossier_an_uid,
        bool_or(type_acte = 'RetraitInitiative_Type')               as retire,
        (array_agg(lower(statut_conclusion) order by date_acte desc nulls last)
            filter (where type_acte = 'Decision_Type' and statut_conclusion is not null))[1]
                                                                    as derniere_decision
    from {{ ref('stg_an__actes') }}
    group by 1
),

legislature_courante as (
    select max(legislature) as n from {{ ref('stg_an__dossiers') }}
),

an_procacc as (
    select dossier_an_uid, min(date_acte) as date_procedure_acceleree
    from {{ ref('stg_an__actes') }}
    where type_acte = 'ProcedureAccelere_Type'
    group by 1
),

senat_dates as (
    select senat_signet, min(premiere_seance) as debut, max(derniere_seance) as fin,
        min(prochaine_seance) as prevue
    from {{ ref('stg_senat__lectures') }}
    group by 1
)

select
    d.dossier_id,
    d.dossier_an_uid,
    d.senat_signet,
    d.confirme_par                                          as lien_an_senat,
    coalesce(an.titre, s.titre_court)                       as titre,
    s.intitule,
    coalesce(s.type_libelle, an.procedure_libelle)          as type,
    an.procedure_libelle                                    as procedure_an,
    {{ nature }}                                            as nature,
    -- Projet de loi (Gouvernement) ou proposition (parlementaires) ; sinon null.
    case
        when coalesce(s.type_libelle, an.procedure_libelle) ~* '^projet' then 'gouvernement'
        when coalesce(s.type_libelle, an.procedure_libelle) ~* '^proposition' then 'parlementaire'
    end                                                     as initiative,
    dep.assemblee                                           as assemblee_depot,
    coalesce(s.date_procedure_acceleree, pa.date_procedure_acceleree) as date_procedure_acceleree,
    coalesce(an.legislature, s.an_legislature)              as legislature,
    case
        when p.loi_numero is not null or l.jorftext_id is not null then 'promulgué'
        when s.etat_code = '04' then 'adopté'
        when s.etat_code = '03' then 'rejeté'
        when s.etat_code = '05' then 'caduc'
        when s.etat_code = '06' then 'retiré'
        when s.etat_code = '02' then 'fusionné'
        when s.etat_code = '01' then 'en cours'
        -- Dossier connu de l'AN seule : rapports, missions, motions… ne sont pas des textes.
        when {{ nature }} = 'autre' then 'non législatif'
        when ai.retire then 'retiré'
        when ai.derniere_decision like 'rejet%' then 'rejeté'
        when {{ nature }} = 'résolution'
             and ai.derniere_decision ~ '^(adopt|considérée comme définitive)' then 'adopté'
        -- Resté sans suite à la fin de sa législature : caduc (règle propre à l'AN).
        when an.legislature < lc.n then 'caduc'
        when an.legislature = lc.n then 'en cours'
        else 'inconnu'
    end                                                     as statut,
    p.loi_numero,
    p.loi_nor,
    p.date_promulgation,
    l.jorftext_id,
    least(ad.debut, sd.debut)                               as date_debut,
    greatest(ad.fin, sd.fin)                                as date_derniere_etape,
    least(ad.prevue, sd.prevue)                             as date_prevue,
    an.senat_url,
    -- Dossier connu de l'AN seule : lien construit comme celui des scrutins.
    coalesce(s.an_url, case when d.dossier_an_uid is not null and an.legislature is not null then
        'https://www.assemblee-nationale.fr/dyn/' || an.legislature || '/dossiers/' || d.dossier_an_uid
    end)                                                    as an_url
from {{ ref('int_dossiers') }} d
left join {{ ref('stg_an__dossiers') }} an using (dossier_an_uid)
left join {{ ref('stg_senat__dossiers') }} s on s.senat_signet = d.senat_signet
left join {{ ref('int_promulgations') }} p using (dossier_id)
left join {{ ref('int_loi_dossiers') }} l using (dossier_id)
left join an_issue ai on ai.dossier_an_uid = d.dossier_an_uid
left join an_procacc pa on pa.dossier_an_uid = d.dossier_an_uid
left join {{ ref('int_depots') }} dep on dep.dossier_id = d.dossier_id
cross join legislature_courante lc
left join an_dates ad on ad.dossier_an_uid = d.dossier_an_uid
left join senat_dates sd on sd.senat_signet = d.senat_signet
