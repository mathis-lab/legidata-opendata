-- Correspondances dossier AN ↔ dossier Sénat, de deux sources indépendantes :
--   * l'AN donne l'URL du dossier Sénat (senatChemin → signet) ;
--   * le Sénat donne l'URL du dossier AN (uid DLR… ou titreChemin + législature).
-- On ne garde qu'un partenaire de chaque côté : d'abord le lien confirmé par les deux
-- sources, puis la législature AN la plus récente.
with an as (
    select dossier_an_uid, legislature, titre_chemin, senat_signet
    from {{ ref('stg_an__dossiers') }}
),

senat as (
    select senat_signet, an_legislature, an_chemin
    from {{ ref('stg_senat__dossiers') }}
),

liens as (
    select an.dossier_an_uid, an.senat_signet, 'an' as par
    from an
    join senat using (senat_signet)

    union all

    select an.dossier_an_uid, senat.senat_signet, 'senat'
    from senat
    join an
        on an.dossier_an_uid = senat.an_chemin
        or (an.legislature = senat.an_legislature and an.titre_chemin = senat.an_chemin)
),

groupes as (
    select
        l.dossier_an_uid,
        l.senat_signet,
        string_agg(distinct l.par, '+' order by l.par) as confirme_par,
        count(distinct l.par) as nb_sources,
        max(an.legislature) as legislature
    from liens l
    join an using (dossier_an_uid)
    group by 1, 2
),

classes as (
    select
        *,
        row_number() over (
            partition by senat_signet order by nb_sources desc, legislature desc, dossier_an_uid
        ) as rang_senat,
        row_number() over (
            partition by dossier_an_uid order by nb_sources desc, senat_signet desc
        ) as rang_an
    from groupes
)

select dossier_an_uid, senat_signet, confirme_par
from classes
where rang_senat = 1 and rang_an = 1
