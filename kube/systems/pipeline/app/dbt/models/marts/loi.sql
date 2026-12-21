-- Lois publiées au JO, avec leur dossier parlementaire, leur version consolidée (LEGI) et
-- leur dossier Légifrance (DOLE).
{{ config(indexes=[
    {'columns': ['jorftext_id'], 'unique': true},
    {'columns': ['dossier_id']},
    {'columns': ['nor']},
    {'columns': ['loi_numero']},
]) }}

select
    j.jorftext_id,
    j.nature,
    j.loi_numero,
    j.nor,
    j.date_texte,
    j.date_publication,
    j.titre,
    ld.dossier_id,
    ld.methode                                  as lien_dossier,
    lg.legitext_id,
    lg.etat                                     as etat_consolide,
    dole.dole_id
from {{ ref('stg_dila__jorf_lois') }} j
left join {{ ref('int_loi_dossiers') }} ld using (jorftext_id)
left join (
    select distinct on (jorftext_id) jorftext_id, legitext_id, etat
    from {{ ref('stg_dila__legi_lois') }}
    order by jorftext_id, legitext_id
) lg using (jorftext_id)
left join (
    select distinct on (jorftext_id) jorftext_id, dole_id
    from {{ ref('stg_dila__dole') }}
    order by jorftext_id, date_modification desc nulls last
) dole using (jorftext_id)
