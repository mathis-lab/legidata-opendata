-- Scrutins publics de l'AN (séance) : objet, sort, décompte. Seul un vote public (scrutin
-- ordinaire ou solennel, motion…) a un scrutin : un vote à main levée n'en laisse aucun.
-- Le dossier n'est renseigné dans l'objet qu'à partir de la 17e législature.
{{ config(materialized='table', indexes=[
    {'columns': ['scrutin_uid'], 'unique': true},
    {'columns': ['seance_uid']},
]) }}

with objets as (
    select distinct on (uid) uid, xml
    from {{ source('raw_an', 'document') }}
    where tag = 'scrutin'
    order by uid, legislature desc
),

champs as (
    select o.uid, x.*
    from objets o,
        xmltable('/*' passing o.xml columns
            legislature    text path {{ an_path(['legislature']) }},
            numero         text path {{ an_path(['numero']) }},
            date_scrutin   text path {{ an_path(['dateScrutin']) }},
            seance_uid     text path {{ an_path(['seanceRef']) }},
            type_vote      text path {{ an_path(['typeVote/libelleTypeVote']) }},
            sort           text path {{ an_path(['sort/code']) }},
            titre          text path {{ an_path(['objet/libelle', 'titre']) }},
            dossier_an_uid text path {{ an_path(['objet/dossierLegislatif/dossierRef']) }},
            mode           text path {{ an_path(['modePublicationDesVotes']) }},
            votants        text path {{ an_path(['syntheseVote/nombreVotants']) }},
            exprimes       text path {{ an_path(['syntheseVote/suffragesExprimes']) }},
            pour           text path {{ an_path(['syntheseVote/decompte/pour']) }},
            contre         text path {{ an_path(['syntheseVote/decompte/contre']) }},
            abstentions    text path {{ an_path(['syntheseVote/decompte/abstentions', 'syntheseVote/decompte/abstention']) }},
            non_votants    text path {{ an_path(['syntheseVote/decompte/nonVotants']) }}
        ) x
)

select
    uid                                                         as scrutin_uid,
    nullif(legislature, '')::int                                as legislature,
    nullif(numero, '')::int                                     as numero,
    {{ date_plausible("left(nullif(date_scrutin, ''), 10)::date") }} as date_scrutin,
    nullif(seance_uid, '')                                      as seance_uid,
    nullif(type_vote, '')                                       as type_vote,
    nullif(sort, '')                                            as sort,
    nullif(regexp_replace(trim(titre), '\s+', ' ', 'g'), '')    as titre,
    nullif(dossier_an_uid, '')                                  as dossier_an_uid,
    -- DecompteNominatif : tous les votants nommés ; DecompteDissidentsPositionGroupe (une
    -- partie de la 14e) : seuls ceux qui s'écartent de la position de leur groupe.
    case mode when 'DecompteNominatif' then 'nominatif'
              when 'DecompteDissidentsPositionGroupe' then 'dissidents' end as mode,
    nullif(votants, '')::int                                    as votants,
    nullif(exprimes, '')::int                                   as exprimes,
    nullif(pour, '')::int                                       as pour,
    nullif(contre, '')::int                                     as contre,
    nullif(abstentions, '')::int                                as abstentions,
    nullif(non_votants, '')::int                                as non_votants
from champs
