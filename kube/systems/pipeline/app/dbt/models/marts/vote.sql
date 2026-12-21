-- Vote de chaque élu à chaque scrutin public. Groupe : celui du jour du vote à l'AN ; au
-- Sénat, celui des signatures d'amendements autour de cette date (int_senat_groupes), sinon
-- le dernier connu. Scrutins AN « dissidents »
-- (14e législature) : seuls les élus qui s'écartent de leur groupe y figurent.
{{ config(indexes=[
    {'columns': ['scrutin_id']},
    {'columns': ['elu_id']},
]) }}

select
    'an:' || v.scrutin_uid                      as scrutin_id,
    'AN'                                        as assemblee,
    'an:' || v.acteur_uid                       as elu_id,
    coalesce(nullif(trim(concat_ws(' ', a.civilite, a.prenom, a.nom)), ''), v.acteur_uid) as elu,
    coalesce(g.libelle_abrege, g.libelle)       as groupe,
    v.position,
    v.par_delegation,
    v.cause                                     as mention
from {{ ref('stg_an__votes') }} v
left join {{ ref('stg_an__acteurs') }} a on a.acteur_uid = v.acteur_uid
left join {{ ref('stg_an__organes') }} g on g.organe_uid = v.groupe_uid

union all

select
    'senat:' || v.scrutin_id,
    'Sénat',
    'senat:' || v.senmat,
    coalesce(s.nom, v.senmat),
    coalesce(gp.groupe, s.groupe),
    v.position,
    v.delegue_par is not null,
    coalesce(v.statut, v.fonction)
from {{ ref('stg_senat__votes') }} v
left join {{ ref('stg_senat__senateurs') }} s using (senmat)
left join {{ ref('stg_senat__scrutins') }} sc on sc.scrutin_id = v.scrutin_id
left join {{ ref('int_senat_groupes') }} gp
    on gp.senmat = v.senmat and sc.date_scrutin >= gp.debut and sc.date_scrutin < gp.fin
