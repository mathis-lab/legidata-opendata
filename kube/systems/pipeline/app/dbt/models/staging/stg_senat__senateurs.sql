-- Sénateurs (Ameli sen_ameli) : nom et groupe actuel, par matricule (celui des votes).
-- Le groupe n'est pas daté : c'est le dernier connu, pas forcément celui du jour du vote.
select distinct on (trim(s.mat::text))
    trim(s.mat::text)                                           as senmat,
    nullif(trim(concat_ws(' ', s.qua, s.prenomuse, initcap(s.nomuse collate "fr-x-icu"))), '') as nom,
    nullif(trim(g.libcou::text), '')                            as groupe
from {{ source('raw_senat', 'ameli_sen_ameli') }} s
left join {{ source('raw_senat', 'ameli_grppol_ameli') }} g on g.entid = s.grpid
order by trim(s.mat::text), s.entid desc
