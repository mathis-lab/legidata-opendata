-- Lois consolidées (fonds LEGI, version du texte) : un LEGITEXT par loi, relié à sa
-- publication au JO par CID (= JORFTEXT d'origine).
{{ config(materialized='table', indexes=[
    {'columns': ['legitext_id'], 'unique': true},
    {'columns': ['jorftext_id']},
]) }}

with versions as (
    select distinct on (id) id, xml
    from {{ source('raw_dila', 'document') }}
    where fonds = 'legi'
      and id like 'LEGITEXT%'
      and path like '%/texte/version/%'
      and xml like '%<NATURE>LOI%'
    order by id, path
)

select
    id                                          as legitext_id,
    {{ tag_text('CID') }}                       as jorftext_id,
    {{ tag_text('NATURE') }}                    as nature,
    upper({{ tag_text('NOR') }})                as nor,
    {{ tag_text('NUM') }}                       as loi_numero,
    {{ tag_text('ETAT') }}                      as etat,
    {{ tag_text('DATE_DEBUT') }}::date          as date_debut,
    nullif({{ tag_text('DATE_FIN') }}, '2999-01-01')::date as date_fin,
    {{ tag_text('TITREFULL') }}                 as titre
from versions
