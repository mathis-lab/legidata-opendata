-- Passages d'un dossier devant une assemblée (Dosleg lecass), dans l'ordre de la navette.
-- codass : S Sénat, A Assemblée nationale, C commission mixte paritaire…
-- Séances : date_seance.lecidt porte l'identifiant du passage (lecass.lecassidt).
-- Dates passées seulement : une séance programmée est une prochaine_seance. Une séance datée
-- après la loi elle-même (Dosleg loi.date_loi) est écartée.
with jours as (
    select ds.lecidt, {{ date_plausible('ds.date_s::date') }} as jour, l.date_loi::date as date_loi
    from {{ source('raw_senat', 'dosleg_date_seance') }} ds
    left join {{ source('raw_senat', 'dosleg_lecass') }} a on trim(a.lecassidt::text) = trim(ds.lecidt::text)
    left join {{ source('raw_senat', 'dosleg_lecture') }} lec on trim(lec.lecidt::text) = trim(a.lecidt::text)
    left join {{ source('raw_senat', 'dosleg_loi') }} l on trim(l.loicod::text) = trim(lec.loicod::text)
),

seances as (
    select lecidt,
        min(jour) filter (where jour <= current_date) as premiere_seance,
        max(jour) filter (where jour <= current_date) as derniere_seance,
        min(jour) filter (where jour > current_date)  as prochaine_seance
    from jours
    where date_loi is null or jour <= date_loi
    group by lecidt
)

select
    trim(a.lecassidt::text)                       as lecass_id,
    trim(lec.lecidt::text)                        as lecture_id,
    lower(trim(l.signet::text))                   as senat_signet,
    trim(lec.typleccod::text)                     as lecture_code,
    trim(tl.typleclib::text)                      as lecture_libelle,
    tl.typlecord                            as lecture_ordre,
    trim(a.codass::text)                          as assemblee,
    a.ordreass                              as ordre_assemblee,
    s.premiere_seance,
    s.derniere_seance,
    s.prochaine_seance
from {{ source('raw_senat', 'dosleg_lecass') }} a
join {{ source('raw_senat', 'dosleg_lecture') }} lec on trim(lec.lecidt::text) = trim(a.lecidt::text)
join {{ source('raw_senat', 'dosleg_loi') }} l on trim(l.loicod::text) = trim(lec.loicod::text)
left join {{ source('raw_senat', 'dosleg_typlec') }} tl on trim(tl.typleccod::text) = trim(lec.typleccod::text)
left join seances s on trim(s.lecidt::text) = trim(a.lecassidt::text)
