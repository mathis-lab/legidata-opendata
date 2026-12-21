-- Dossiers inscrits à l'ordre du jour de chaque séance de l'AN qui a eu un scrutin
-- (réunions, points de l'ordre du jour) : départagent les amendements de même numéro.
{{ config(materialized='table', indexes=[{'columns': ['seance_uid']}]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'reunion'
      and uid in (select seance_uid from {{ ref('stg_an__scrutins') }})
    order by uid, legislature desc
)

select distinct o.uid as seance_uid, x.dossier_an_uid
from objets o,
    xmltable('//*[local-name()=''pointODJ'']/*[local-name()=''dossiersLegislatifsRefs'']/*[local-name()=''dossierRef'']'
        passing o.xml columns dossier_an_uid text path '.') x
where nullif(x.dossier_an_uid, '') is not null
