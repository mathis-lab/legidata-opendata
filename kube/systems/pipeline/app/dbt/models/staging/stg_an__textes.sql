-- Documents AN (projets, propositions, textes adoptés, rapports…) et leur dossier.
{{ config(materialized='table', indexes=[
    {'columns': ['texte_uid'], 'unique': true},
    {'columns': ['dossier_an_uid']},
]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'document'
    order by uid, legislature desc
)

select
    uid                                                                         as texte_uid,
    {{ an_text('/a:document/a:legislature') }}::int                             as legislature,
    {{ an_text('/a:document/a:dossierRef') }}                                   as dossier_an_uid,
    {{ an_text('/a:document/a:denominationStructurelle') }}                     as denomination,
    {{ an_text('/a:document/a:titres/a:titrePrincipal') }}                      as titre,
    {{ an_text('/a:document/a:classification/a:famille/a:depot/a:libelle') }}   as famille,
    left({{ an_text('/a:document/a:cycleDeVie/a:chrono/a:dateDepot') }}, 10)::date as date_depot
from objets
