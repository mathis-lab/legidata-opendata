-- Votes nominatifs des scrutins de l'AN : un député, sa position, son groupe au moment du
-- vote. Les listes « mise au point » (intentions rectifiées après coup) ne sont pas lues :
-- elles ne changent pas le résultat proclamé.
{{ config(materialized='table', indexes=[
    {'columns': ['scrutin_uid']},
    {'columns': ['acteur_uid']},
]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'scrutin'
    order by uid, legislature desc
)

select
    o.uid                                                       as scrutin_uid,
    x.acteur_uid,
    nullif(x.groupe_uid, '')                                    as groupe_uid,
    -- Listes : pours / contres (15e →), pour / contre (14e), abstentions, nonVotants…
    case x.liste
        when 'pours' then 'pour' when 'pour' then 'pour'
        when 'contres' then 'contre' when 'contre' then 'contre'
        when 'abstentions' then 'abstention'
        when 'nonVotants' then 'non-votant'
        when 'nonVotantsVolontaires' then 'non-votant volontaire'
    end                                                         as position,
    coalesce(x.par_delegation = 'true', false)                  as par_delegation,
    -- PAN : président de séance, PSE : présidence, MG : membre du Gouvernement…
    nullif(x.cause, '')                                         as cause
from objets o,
    xmltable('//*[local-name()=''decompteNominatif'']/*/*[local-name()=''votant'']'
        passing o.xml columns
        acteur_uid     text path '*[local-name()=''acteurRef'']',
        liste          text path 'local-name(..)',
        groupe_uid     text path '../../../../*[local-name()=''organeRef'']',
        par_delegation text path '*[local-name()=''parDelegation'']',
        cause          text path '*[local-name()=''causePositionVote'']'
    ) x
where nullif(x.acteur_uid, '') is not null
