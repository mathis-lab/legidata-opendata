-- Actes législatifs des dossiers AN, à tous les niveaux (étape, sous-étape, dépôt,
-- décision, promulgation…). code_acte donne la position : AN1, AN1-COM-FOND, PROM-PUB…
-- Un acte peut figurer dans deux dossiers (décision ou vote communs, ~150 cas) : la clé
-- est le couple (dossier, acte).
{{ config(materialized='table', indexes=[
    {'columns': ['dossier_an_uid', 'acte_uid'], 'unique': true},
]) }}

with actes as (
    select
        d.uid as dossier_an_uid,
        unnest({{ an_nodes('//a:acteLegislatif', 'd.xml') }}) as acte
    from (
        select distinct on (uid) uid, xml
        from {{ source('raw_an', 'document') }}
        where tag = 'dossierParlementaire'
        order by uid, legislature desc
    ) d
),

lus as (
    select
        dossier_an_uid,
        {{ an_text('/a:acteLegislatif/a:uid', 'acte') }}                         as acte_uid,
        {{ an_text('/a:acteLegislatif/a:codeActe', 'acte') }}                    as code_acte,
        {{ an_text('/a:acteLegislatif/a:libelleActe/a:nomCanonique', 'acte') }} as libelle,
        (xpath('/a:acteLegislatif/@xsi:type|/acteLegislatif/@xsi:type', acte, {{ an_ns() }}))[1]::text as type_acte,
        {{ an_text('/a:acteLegislatif/a:dateActe', 'acte') }}                    as date_acte_brute,
        {{ an_text('/a:acteLegislatif/a:organeRef', 'acte') }}                   as organe_ref,
        coalesce(
            {{ an_text('/a:acteLegislatif/a:texteAssocie', 'acte') }},
            {{ an_text('/a:acteLegislatif/a:texteAdopte', 'acte') }},
            {{ an_text('/a:acteLegislatif/a:texteLoiRef', 'acte') }},
            {{ an_text('/a:acteLegislatif/a:textesAssocies/a:texteAssocie/a:refTexteAssocie', 'acte') }})
                                                                                 as texte_ref,
        {{ an_text('/a:acteLegislatif/a:statutConclusion/a:libelle', 'acte') }}  as statut_conclusion,
        {{ an_text('/a:acteLegislatif/a:codeLoi', 'acte') }}                     as loi_numero,
        {{ an_text('/a:acteLegislatif/a:infoJO/a:referenceNOR', 'acte') }}       as loi_nor,
        {{ an_text('/a:acteLegislatif/a:infoJO/a:dateJO', 'acte') }}             as date_jo_brute,
        {{ an_nodes('/a:acteLegislatif/a:rapporteurs/a:rapporteur/a:acteurRef/text()', 'acte') }}::text[]
                                                                                 as rapporteurs
    from actes
)

select
    acte_uid,
    dossier_an_uid,
    code_acte,
    -- AN1, SN2, CMP, PROM… : les étapes de premier niveau n'ont pas de tiret.
    position('-' in code_acte) = 0                         as est_etape,
    split_part(code_acte, '-', 1)                          as etape_code,
    libelle,
    type_acte,
    {{ date_plausible('left(date_acte_brute, 10)::date') }} as date_acte,
    organe_ref,
    texte_ref,
    statut_conclusion,
    loi_numero,
    upper(loi_nor)                                         as loi_nor,
    {{ date_plausible('left(date_jo_brute, 10)::date') }} as date_jo,
    rapporteurs
from lus
where acte_uid is not null
