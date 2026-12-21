-- Lois publiées au Journal officiel (fonds JORF, version du texte). Lecture par regex du
-- XML gardé en texte : le filtre sur l'id et le chemin réduit d'abord les ~12 M fichiers.
{{ config(materialized='table', indexes=[
    {'columns': ['jorftext_id'], 'unique': true},
    {'columns': ['nor']},
    {'columns': ['loi_numero']},
]) }}

with versions as (
    select distinct on (id) id, xml
    from {{ source('raw_dila', 'document') }}
    where fonds = 'jorf'
      and id like 'JORFTEXT%'
      and path like '%/texte/version/%'
      and xml like '%<NATURE>LOI%'
    order by id, path
)

select
    id                                          as jorftext_id,
    {{ tag_text('NATURE') }}                    as nature,
    upper({{ tag_text('NOR') }})                as nor,
    {{ tag_text('NUM') }}                       as loi_numero,
    {{ date_plausible(tag_text('DATE_TEXTE') ~ '::date') }} as date_texte,
    {{ date_plausible(tag_text('DATE_PUBLI') ~ '::date') }} as date_publication,
    {{ tag_text('TITREFULL') }}                 as titre
from versions
