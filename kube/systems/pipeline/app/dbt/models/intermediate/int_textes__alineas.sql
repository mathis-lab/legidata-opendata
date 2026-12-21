-- Alinéas de chaque article des textes archivés. Un article va de son titre au titre suivant
-- ou à la première coupure (titre, chapitre, fin du dispositif). Numérotation : la pastille du
-- Sénat quand la page en a, sinon le rang du bloc dans l'article (mentions exclues).
-- Un article présent deux fois dans une page (exposé des motifs puis dispositif) : la dernière
-- occurrence, celle du dispositif, est gardée.
{{ config(materialized='table', indexes=[{'columns': ['assemblee', 'cle', 'article']}]) }}

with blocs as (
    select
        *,
        count(*) filter (where est_titre or est_coupure)
            over (partition by assemblee, cle order by ordre) as groupe,
        count(*) filter (where est_pastille)
            over (partition by assemblee, cle order by ordre) as rang_pastille
    from {{ ref('stg_textes__blocs') }}
),

titres as (
    select assemblee, cle, groupe, article,
        row_number() over (partition by assemblee, cle, article order by groupe desc) as dernier
    from blocs
    where est_titre and article is not null
),

articles as (
    select assemblee, cle, groupe, article,
        row_number() over (partition by assemblee, cle order by groupe) as article_ordre
    from titres
    where dernier = 1
),

pastilles as (
    select assemblee, cle, groupe, rang_pastille, nullif(substring(pastille from '^\s*(\d{1,6})'), '')::int as pastille
    from blocs
    where est_pastille
),

contenu as (
    select
        a.assemblee, a.cle, a.article, a.article_ordre, b.ordre, b.texte,
        p.pastille,
        bool_or(p.pastille is not null) over (partition by a.assemblee, a.cle) as pastillee
    from articles a
    join blocs b using (assemblee, cle, groupe)
    left join pastilles p
        on p.assemblee = b.assemblee and p.cle = b.cle and p.groupe = b.groupe
        and p.rang_pastille = b.rang_pastille
    where not (b.est_titre or b.est_coupure or b.est_mention or b.est_pastille)
),

numerotes as (
    select *,
        case when pastillee then pastille
             else row_number() over (partition by assemblee, cle, article order by ordre)::int
        end as alinea
    from contenu
)

select
    assemblee, cle, article, article_ordre, alinea,
    string_agg(texte, ' ' order by ordre) as texte,
    min(ordre) as ordre
from numerotes
where alinea is not null
group by assemblee, cle, article, article_ordre, alinea
