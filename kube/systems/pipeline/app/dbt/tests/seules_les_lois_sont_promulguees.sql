-- Une résolution ou un dossier de contrôle n'est jamais promulgué : un tel dossier relié à une
-- loi du JO trahit une liaison AN ↔ Sénat ou dossier ↔ JO fausse, ou un type mal classé.
{{ config(severity='warn') }}

select dossier_id, type, nature, loi_numero, jorftext_id
from {{ ref('dossier') }}
where nature <> 'loi' and (statut = 'promulgué' or jorftext_id is not null)
