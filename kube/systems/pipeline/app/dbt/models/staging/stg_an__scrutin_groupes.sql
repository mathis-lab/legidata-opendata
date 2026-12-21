-- Groupes de chaque scrutin de l'AN : effectif du groupe ce jour-là et sa position
-- majoritaire. Complète les votes nominatifs : les absents (effectif moins votants) et, pour
-- les scrutins « dissidents » de la 14e législature, la position des non-nommés.
{{ config(materialized='table', indexes=[{'columns': ['scrutin_uid']}]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'scrutin'
    order by uid, legislature desc
)

select
    o.uid                                                       as scrutin_uid,
    x.groupe_uid,
    nullif(x.membres, '')::int                                  as membres,
    nullif(x.position_majoritaire, '')                          as position_majoritaire
from objets o,
    xmltable('//*[local-name()=''ventilationVotes'']//*[local-name()=''groupe'']'
        passing o.xml columns
        groupe_uid           text path '*[local-name()=''organeRef'']',
        membres              text path '*[local-name()=''nombreMembresGroupe'']',
        position_majoritaire text path '*[local-name()=''vote'']/*[local-name()=''positionMajoritaire'']'
    ) x
where nullif(x.groupe_uid, '') is not null
