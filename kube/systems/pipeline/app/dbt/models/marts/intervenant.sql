-- Qui porte le texte : auteurs (et cosignataires) du texte déposé, rapporteurs de chaque
-- assemblée. Deux sources : Dosleg (noms, qualité, cosignataires, rapports du Sénat et de
-- l'AN) et le dossier AN (initiateur, nominations de rapporteurs). Pour chaque groupe
-- (auteurs ; rapporteurs d'une assemblée), une seule source : Dosleg pour les auteurs et le
-- Sénat, l'AN pour ses propres rapporteurs, l'autre à défaut.
{{ config(indexes=[{'columns': ['dossier_id']}]) }}

with senat as (
    select d.dossier_id, i.assemblee, i.role, i.ordre, i.civilite, i.nom, i.qualite, i.fonction,
        i.document, 'senat' as source
    from {{ ref('stg_senat__intervenants') }} i
    join {{ ref('int_dossiers') }} d using (senat_signet)
),

an_initiateurs as (
    select d.dossier_id, dep.assemblee, 'auteur' as role, u.ordre::int as ordre,
        ac.civilite, nullif(trim(concat_ws(' ', ac.prenom, ac.nom)), '') as nom,
        case o.code_type
            when 'GOUVERNEMENT' then 'membre du Gouvernement'
            when 'SENAT' then 'sénateur'
            when 'ASSEMBLEE' then 'député'
        end as qualite,
        null as fonction, null as document, 'an' as source
    from {{ ref('stg_an__dossiers') }} an
    cross join lateral unnest(an.initiateur_acteurs) with ordinality u(acteur_uid, ordre)
    join {{ ref('int_dossiers') }} d using (dossier_an_uid)
    left join {{ ref('int_depots') }} dep on dep.dossier_id = d.dossier_id
    left join {{ ref('stg_an__acteurs') }} ac on ac.acteur_uid = u.acteur_uid
    left join {{ ref('stg_an__organes') }} o on o.organe_uid = an.initiateur_organe
),

an_rapporteurs as (
    select d.dossier_id,
        case when a.code_acte like 'SN%' then 'Sénat' when a.code_acte like 'CMP%' then 'CMP' else 'AN' end,
        case when a.code_acte like '%-COM-AVIS-%' then 'rapporteur pour avis' else 'rapporteur' end,
        u.ordre::int, ac.civilite, nullif(trim(concat_ws(' ', ac.prenom, ac.nom)), ''),
        case when a.code_acte like 'SN%' then 'sénateur' when a.code_acte like 'AN%' then 'député' end,
        null, null, 'an'
    from {{ ref('stg_an__actes') }} a
    cross join lateral unnest(a.rapporteurs) with ordinality u(acteur_uid, ordre)
    join {{ ref('int_dossiers') }} d using (dossier_an_uid)
    left join {{ ref('stg_an__acteurs') }} ac on ac.acteur_uid = u.acteur_uid
    where a.type_acte = 'NominRapporteurs_Type'
),

candidats as (
    select *,
        case when role in ('auteur', 'cosignataire') then 'auteurs' else role || ':' || assemblee end as groupe,
        case
            when role in ('auteur', 'cosignataire') then (source = 'an')::int
            when assemblee = 'AN' then (source = 'senat')::int
            else (source = 'an')::int
        end as priorite
    from (
        select * from senat
        union all select * from an_initiateurs
        union all select * from an_rapporteurs
    ) x
    where nom is not null
),

classes as (
    select *, min(priorite) over (partition by dossier_id, groupe) as meilleure
    from candidats
),

retenus as (
    select distinct on (dossier_id, groupe, nom) *
    from classes
    where priorite = meilleure
    order by dossier_id, groupe, nom, ordre nulls last
)

select dossier_id, assemblee, role, ordre, civilite, nom, qualite, fonction, document, source
from retenus
