-- Députés et autres acteurs de l'AN : nom d'usage des auteurs d'amendements.
{{ config(materialized='table', indexes=[{'columns': ['acteur_uid'], 'unique': true}]) }}

select distinct on (uid)
    uid                                                         as acteur_uid,
    {{ tag_text('civ', 'xml::text') }}                          as civilite,
    {{ tag_text('prenom', 'xml::text') }}                       as prenom,
    {{ tag_text('nom', 'xml::text') }}                          as nom
from {{ source('raw_an', 'document') }}
where tag = 'acteur'
order by uid, legislature desc
