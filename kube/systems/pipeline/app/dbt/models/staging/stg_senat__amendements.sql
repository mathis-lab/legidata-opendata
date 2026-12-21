-- Amendements déposés au Sénat (Ameli) : sort, avis, premier signataire, subdivision visée,
-- texte. Le texte amendé donne le dossier. Un amendement déclaré irrecevable n'a pas de sort
-- (sorid vide) : on prend alors le libellé de l'irrecevabilité (irrid). Un amendement retiré
-- avant d'être examiné n'en a pas non plus : son état (etaid 8, « retiré avant séance » ou
-- « avant réunion » sur senat.fr) le dit. L'auteur est le premier signataire ; le Gouvernement
-- (entité de type B) et parfois une commission (type C) déposent sans signataire.
with premier_signataire as (
    select distinct on (amdid) amdid, qua, prenomuse, nomuse, grpid
    from {{ source('raw_senat', 'ameli_amdsen') }}
    order by amdid, rng
)

select
    a.id::text                                                as amendement_id,
    t.id                                                      as texte_id,
    nullif(trim(a.num::text), '')                             as numero,
    nullif(substring(trim(a.num::text) from '\d{1,9}'), '')::int as numero_ordre,
    lower(trim(t.doslegsignet::text))                         as senat_signet,
    nullif(trim(t.num::text), '')                             as texte_numero,
    -- Clé de la page du texte sur senat.fr (/leg/pjl20-551.html), comme `legidata.textes`.
    case when ses.ann between 1958 and 2999 and trim(t.num::text) ~ '^\d' then
        case when t.natid in (1, 4, 5) then 'pjl' when t.natid in (2, 7, 8) then 'ppl'
             when t.natid = 3 then 'ppr' end
        || lpad((ses.ann % 100)::text, 2, '0') || '-'
        || lpad(substring(trim(t.num::text) from '^\d{1,9}')::bigint::text, 3, '0')
    end                                                       as texte_cle,
    ses.ann::int                                              as session_annee,
    {{ date_plausible('a.datdep::date') }}                    as date_depot,
    trim(a.sorid::text)                                       as sort_code,
    coalesce(nullif(trim(s.lib::text), ''), nullif(trim(irr.libirr::text), ''),
        case when a.etaid = 8 then
            case when trim(a.num::text) like 'COM-%' then 'Retiré avant réunion' else 'Retiré avant séance' end
        end)                                                  as sort,
    case trim(s.typ::text) when 'S' then 'séance' when 'C' then 'commission' end as sort_niveau,
    coalesce(
        nullif(trim(concat_ws(' ', ps.qua, ps.prenomuse, initcap(ps.nomuse collate "fr-x-icu"))), ''),
        case trim(ent.typ::text) when 'B' then 'Gouvernement' when 'C' then nullif(trim(com.lil::text), '') end
    )                                                         as auteur,
    coalesce(nullif(trim(g.libcou::text), ''), nullif(trim(a.libgrp::text), '')) as groupe,
    nullif(trim(sub.lib::text), '')                           as division,
    a.alinea                                                  as alinea,
    nullif(trim(avc.lib::text), '')                           as avis_commission,
    nullif(trim(avg.lib::text), '')                           as avis_gouvernement,
    nullif(trim(a.dis), '')                                   as dispositif,
    nullif(trim(a.obj), '')                                   as objet
from {{ source('raw_senat', 'ameli_amd') }} a
left join {{ source('raw_senat', 'ameli_txt_ameli') }} t on t.id = a.txtid
left join {{ source('raw_senat', 'ameli_ses') }} ses on ses.id = t.sesdepid
left join {{ source('raw_senat', 'ameli_sor') }} s on trim(s.id::text) = trim(a.sorid::text)
left join {{ source('raw_senat', 'ameli_irr') }} irr on irr.id = a.irrid
left join {{ source('raw_senat', 'ameli_sub') }} sub on sub.id = a.subid
left join {{ source('raw_senat', 'ameli_avicom') }} avc
    on trim(avc.id::text) = trim(a.avcid::text) and trim(avc.id::text) not in ('N', 'G')
left join {{ source('raw_senat', 'ameli_avigvt') }} avg
    on trim(avg.id::text) = trim(a.avgid::text) and trim(avg.id::text) <> 'N'
left join premier_signataire ps on ps.amdid = a.id
left join {{ source('raw_senat', 'ameli_ent') }} ent on ent.id = a.nomentid
left join {{ source('raw_senat', 'ameli_com_ameli') }} com on com.entid = a.nomentid
left join {{ source('raw_senat', 'ameli_grppol_ameli') }} g on g.entid = ps.grpid
