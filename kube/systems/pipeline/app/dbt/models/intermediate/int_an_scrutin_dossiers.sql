-- Dossier de chaque scrutin public AN dont l'objet ne le donne pas (avant la 17e législature,
-- votes solennels) : le texte nommé dans l'objet (« l'ensemble de la proposition de loi
-- relative au droit à l'aide à mourir (première lecture) ») est comparé aux titres des
-- documents AN déposés avant le scrutin. Départage : dossier à l'ordre du jour de la séance,
-- puis dépôt le plus récent ; un seul dossier au meilleur rang, sinon pas de lien.
{{ config(materialized='table', indexes=[{'columns': ['scrutin_uid'], 'unique': true}]) }}

with objets as (
    select scrutin_uid, seance_uid, date_scrutin,
        {{ cle_titre("substring(titre from '(?i)((?:projet|proposition) de (?:loi|résolution).*)$')") }} as cle
    from {{ ref('stg_an__scrutins') }}
    where dossier_an_uid is null
),

textes as (
    select dossier_an_uid, {{ cle_titre('titre') }} as cle, date_depot
    from {{ ref('stg_an__textes') }}
    where dossier_an_uid is not null
      and titre ~* '^\s*(projet|proposition) de (loi|résolution)'
),

candidats as (
    select o.scrutin_uid, t.dossier_an_uid,
        bool_or(sd.seance_uid is not null) as a_l_ordre_du_jour,
        max(t.date_depot) as dernier_depot
    from objets o
    join textes t on t.cle = o.cle and (t.date_depot is null or t.date_depot <= o.date_scrutin)
    left join {{ ref('stg_an__seance_dossiers') }} sd
        on sd.seance_uid = o.seance_uid and sd.dossier_an_uid = t.dossier_an_uid
    group by 1, 2
),

rangs as (
    select *,
        rank() over (partition by scrutin_uid
                     order by a_l_ordre_du_jour desc, dernier_depot desc nulls last) as rang
    from candidats
)

select scrutin_uid, min(dossier_an_uid) as dossier_an_uid
from rangs
where rang = 1
group by 1
having count(*) = 1
