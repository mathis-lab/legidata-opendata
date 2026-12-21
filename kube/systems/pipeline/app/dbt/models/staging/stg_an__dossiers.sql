-- Dossiers législatifs de l'AN (un par uid). Un dossier figure dans le jeu de chaque
-- législature où il a vécu : on garde la version du jeu le plus récent.
{{ config(materialized='table', indexes=[
    {'columns': ['dossier_an_uid'], 'unique': true},
    {'columns': ['senat_signet']},
    {'columns': ['legislature', 'titre_chemin']},
]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'dossierParlementaire'
    order by uid, legislature desc
)

select
    uid                                                                 as dossier_an_uid,
    {{ an_text('/a:dossierParlementaire/a:legislature') }}::int         as legislature,
    {{ an_text('/a:dossierParlementaire/a:titreDossier/a:titre') }}     as titre,
    {{ an_text('/a:dossierParlementaire/a:titreDossier/a:titreChemin') }} as titre_chemin,
    {{ an_text('/a:dossierParlementaire/a:titreDossier/a:senatChemin') }} as senat_url,
    lower(substring(
        {{ an_text('/a:dossierParlementaire/a:titreDossier/a:senatChemin') }}
        from 'dossier-legislatif/([A-Za-z0-9-]+)\.html'))               as senat_signet,
    {{ an_text('/a:dossierParlementaire/a:procedureParlementaire/a:code') }}    as procedure_code,
    {{ an_text('/a:dossierParlementaire/a:procedureParlementaire/a:libelle') }} as procedure_libelle,
    -- Initiateur : parlementaires ou membres du Gouvernement (acteurs) et leur organe
    -- (Sénat, Assemblée, Gouvernement).
    {{ an_nodes('/a:dossierParlementaire/a:initiateur/a:acteurs/a:acteur/a:acteurRef/text()') }}::text[]
                                                                        as initiateur_acteurs,
    ({{ an_nodes('/a:dossierParlementaire/a:initiateur/a:organes/a:organe/a:organeRef/a:uid/text()') }}::text[])[1]
                                                                        as initiateur_organe
from objets
