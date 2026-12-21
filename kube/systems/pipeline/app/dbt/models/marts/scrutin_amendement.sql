-- Amendements mis aux voix par chaque scrutin (int_scrutin_amendements) ; indice dit d'où
-- vient le lien : source (Sénat), dossier ou date (lus dans l'objet du scrutin AN).
{{ config(indexes=[
    {'columns': ['scrutin_id']},
    {'columns': ['amendement_id']},
]) }}

select l.scrutin_id, l.amendement_id, l.indice
from {{ ref('int_scrutin_amendements') }} l
join {{ ref('scrutin') }} s using (scrutin_id)
join {{ ref('amendement') }} a using (amendement_id)
