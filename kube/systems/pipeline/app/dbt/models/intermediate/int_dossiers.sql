-- Clé unifiée des dossiers : un dossier AN (avec son pendant Sénat s'il est relié), ou un
-- dossier Sénat sans pendant AN. dossier_id = uid AN (DLR…) sinon signet Sénat (ppl24-026).
select
    coalesce(an.dossier_an_uid, s.senat_signet)    as dossier_id,
    an.dossier_an_uid,
    coalesce(l.senat_signet, s.senat_signet)        as senat_signet,
    l.confirme_par
from {{ ref('stg_an__dossiers') }} an
left join {{ ref('int_dossier_liens') }} l using (dossier_an_uid)
full join {{ ref('stg_senat__dossiers') }} s on s.senat_signet = l.senat_signet
