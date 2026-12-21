-- Dernier chargement réussi par source : lu par l'API (/api/imports) et base des alertes
-- « aucun delta depuis N jours ». Vue : toujours à jour sans relancer dbt.
{{ config(materialized='view') }}

select
    source,
    max(finished_at) filter (where status = 'succeeded') as last_success_at,
    count(*) filter (where status = 'failed')            as failed_runs
from {{ source('meta', 'import_run') }}
group by source
