-- Dossiers législatifs de Légifrance (fonds DOLE) : la loi publiée (ID_TEXTE_1) et son
-- échéancier d'application.
{{ config(materialized='table', indexes=[
    {'columns': ['dole_id'], 'unique': true},
    {'columns': ['jorftext_id']},
]) }}

with dossiers as (
    select distinct on (id) id, xml
    from {{ source('raw_dila', 'document') }}
    where fonds = 'dole' and id like 'JORFDOLE%'
    order by id, path
)

select
    id                                                  as dole_id,
    {{ tag_text('ID_TEXTE_1') }}                        as jorftext_id,
    {{ tag_text('TITRE') }}                             as titre,
    {{ tag_text('TYPE') }}                              as type,
    {{ tag_text('NUMERO') }}::int                       as legislature,
    {{ tag_text('DATE_CREATION') }}::date               as date_creation,
    {{ tag_text('DATE_DERNIERE_MODIFICATION') }}::date  as date_modification
from dossiers
