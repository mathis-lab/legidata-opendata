-- Organes de l'AN (groupes politiques, commissions…) : libellés des références d'amendements.
{{ config(materialized='table', indexes=[{'columns': ['organe_uid'], 'unique': true}]) }}

select distinct on (uid)
    uid                                 as organe_uid,
    {{ tag_text('codeType', 'xml::text') }}       as code_type,
    {{ tag_text('libelle', 'xml::text') }}        as libelle,
    {{ tag_text('libelleAbrev', 'xml::text') }}   as libelle_abrege
from {{ source('raw_an', 'document') }}
where tag = 'organe'
order by uid, legislature desc
