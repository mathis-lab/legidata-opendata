-- Dossiers législatifs du Sénat (Dosleg `loi`) : un par signet. Les colonnes char(n) de
-- Dosleg sont complétées d'espaces : trim partout.
select
    trim(l.loicod::text)                                              as loicod,
    lower(trim(l.signet::text))                                       as senat_signet,
    trim(l.typloicod::text)                                           as type_code,
    trim(t.typloilib::text)                                           as type_libelle,
    trim(l.etaloicod::text)                                           as etat_code,
    trim(e.etaloilib::text)                                           as etat_libelle,
    nullif(trim(l.loient::text), '')                                  as titre_court,
    nullif(trim(l.loiint::text), '')                                  as intitule,
    nullif(trim(l.numero::text), '')                                  as loi_numero,
    {{ date_plausible('l.date_loi::date') }} as date_loi,
    {{ date_plausible('l.loidatjo::date') }} as date_jo,
    -- Procédure accélérée engagée par le Gouvernement (art. 45 C), retirée le cas échéant.
    {{ date_plausible('l.proaccdat::date') }} as date_procedure_acceleree,
    nullif(trim(l.url_jo::text), '')                                  as jo_url,
    upper(substring(l.url_jo from 'numjo=([A-Za-z0-9]+)'))      as loi_nor,
    substring(l.url_jo from '(JORFTEXT[0-9]{12})')              as jorftext_id,
    nullif(trim(l.url_an::text), '')                                  as an_url,
    -- http://www.assemblee-nationale.fr/17/dossiers/DLR5L17N50724.asp (uid AN)
    -- ou …/16/dossiers/convention_extradition_avec_le_cambodge.asp (titreChemin AN)
    substring(l.url_an from '/([0-9]+)/dossiers/')::int         as an_legislature,
    substring(l.url_an from '/dossiers/(?:[^/]+/)*([^/]+?)\.asp') as an_chemin
from {{ source('raw_senat', 'dosleg_loi') }} l
left join {{ source('raw_senat', 'dosleg_typloi') }} t on trim(t.typloicod::text) = trim(l.typloicod::text)
left join {{ source('raw_senat', 'dosleg_etaloi') }} e on trim(e.etaloicod::text) = trim(l.etaloicod::text)
where nullif(trim(l.signet::text), '') is not null
