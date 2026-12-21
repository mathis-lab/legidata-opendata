-- Amendements déposés à l'AN (séance et commissions) : sort, auteur, division visée, texte.
-- Le schéma de la 14e législature diffère (identifiant/saisine, sort/sortEnSeance, corps sans
-- contenuAuteur) : chaque colonne lit le premier des chemins qui existe.
{{ config(materialized='table', indexes=[
    {'columns': ['amendement_uid'], 'unique': true},
    {'columns': ['texte_uid']},
]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'amendement'
    order by uid, legislature desc
),

champs as (
    select o.uid, x.*
    from objets o,
        xmltable('/*' passing o.xml columns
            legislature   text path {{ an_path(['legislature', 'identifiant/legislature']) }},
            numero        text path {{ an_path(['identification/numeroLong', 'numeroLong']) }},
            numero_ordre  text path {{ an_path(['identification/numeroOrdreDepot', 'identifiant/numero']) }},
            organe_examen text path {{ an_path(['identification/prefixeOrganeExamen', 'identifiant/saisine/organeExamen']) }},
            texte_uid     text path {{ an_path(['texteLegislatifRef', 'identifiant/saisine/refTexteLegislatif']) }},
            parent_uid    text path {{ an_path(['amendementParentRef', 'amendementParent']) }},
            auteur_type   text path {{ an_path(['signataires/auteur/typeAuteur']) }},
            auteur_ref    text path {{ an_path(['signataires/auteur/acteurRef']) }},
            groupe_ref    text path {{ an_path(['signataires/auteur/groupePolitiqueRef']) }},
            signataires   text path {{ an_path(['signataires/libelle', 'signataires/texteAffichable']) }},
            division      text path {{ an_path(['pointeurFragmentTexte/division/titre']) }},
            position      text path {{ an_path(['pointeurFragmentTexte/division/avant_A_Apres']) }},
            dispositif    text path {{ an_path(['corps/contenuAuteur/dispositif', 'corps/dispositif']) }},
            expose        text path {{ an_path(['corps/contenuAuteur/exposeSommaire', 'corps/exposeSommaire']) }},
            date_depot    text path {{ an_path(['cycleDeVie/dateDepot', 'dateDepot']) }},
            date_sort     text path {{ an_path(['cycleDeVie/dateSort']) }},
            sort          text path {{ an_path(['cycleDeVie/sort', 'sort/sortEnSeance']) }},
            etat          text path {{ an_path(['cycleDeVie/etatDesTraitements/etat/libelle', 'etat']) }}
        ) x
)

select
    uid                                                         as amendement_uid,
    nullif(legislature, '')::int                                as legislature,
    nullif(numero, '')                                          as numero,
    -- Numéro d'ordre pour le tri naturel : celui du dépôt, sinon les chiffres du numéro (CL52).
    coalesce(substring(numero_ordre from '^\d{1,9}$'),
             substring(numero from '\d{1,9}'))::int            as numero_ordre,
    nullif(organe_examen, '')                                   as organe_examen,
    nullif(texte_uid, '')                                       as texte_uid,
    nullif(parent_uid, '')                                      as parent_uid,
    -- « Depute » jusqu'en 2020, « Député » ensuite.
    case auteur_type when '' then null when 'Depute' then 'Député' else auteur_type end as auteur_type,
    nullif(auteur_ref, '')                                      as auteur_ref,
    nullif(groupe_ref, '')                                      as groupe_ref,
    nullif(trim(signataires), '')                               as signataires,
    nullif(division, '')                                        as division,
    nullif(position, '')                                        as position,
    nullif(dispositif, '')                                      as dispositif,
    nullif(expose, '')                                          as expose,
    {{ date_plausible("left(nullif(date_depot, ''), 10)::date") }} as date_depot,
    {{ date_plausible("left(nullif(date_sort, ''), 10)::date") }}  as date_sort,
    nullif(sort, '')                                            as sort,
    nullif(etat, '')                                            as etat
from champs
