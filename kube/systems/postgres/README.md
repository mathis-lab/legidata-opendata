# postgres — base legidata (CloudNativePG)

Une ressource [`Cluster`](cluster.yaml) `legidata-pg` (PostgreSQL 18.4, une instance,
Longhorn 50 Gi), gérée par l'opérateur du repo talos (`kube/cloudnative-pg/`).

| Ressource créée par l'opérateur | Usage |
| ------------------------------- | ----- |
| Services `legidata-pg-rw` / `-ro` / `-r` | primaire / réplicas / toutes instances (l'API lit sur `-r`) |
| Secret `legidata-pg-app` | rôle propriétaire `legidata` (`uri`, `user`, `password`) → pipeline |
| rôle `legidata_api` | mot de passe dans le Secret `legidata-pg-api` (créé à la main, cf. [`../../README.md`](../../README.md#bootstrap-une-fois-par-un-admin)) → API |
| rôle `legidata_sql` | mot de passe dans le Secret `legidata-pg-sql` (idem) → [serveur MCP SQL](../mcp-sql/README.md) |

Schémas : `raw_an`, `raw_senat`, `raw_dila`, `meta` (écrits par `legidata db-init` /
`legidata ingest`), `staging`, `marts` (écrits par dbt). `legidata_api` n'a que `USAGE` +
`SELECT` sur `marts` (posés par `db-init`, droits par défaut compris). `legidata_sql` lit tout
(membre de `pg_read_all_data` et `pg_read_all_stats`, posé par l'opérateur), sans rien écrire.

- [`podmonitor.yaml`](podmonitor.yaml) : métriques (port `metrics`) → dashboard Grafana
  « CloudNativePG ».
- [`networkpolicy.yaml`](networkpolicy.yaml) : seuls les pods `part-of=legidata`
  atteignent 5432 ; opérateur, Prometheus et kubelet sur leurs ports.

> ℹ️ **Mono-node** : `instances: 1` et `enablePDB: false` (un PDB à 1 réplica bloque tout
> drain). Une fois multi-node : `instances: 3`, `enablePDB: true`, anti-affinité `required`.

## Vérifier

```bash
kubectl -n legidata get cluster legidata-pg          # STATUS « Cluster in healthy state »
kubectl -n legidata get pods -l cnpg.io/cluster=legidata-pg
kubectl -n legidata describe cluster legidata-pg | grep -A5 'Managed Roles'
```

Shell psql (admin) : `kubectl -n legidata exec -it legidata-pg-1 -- psql -U postgres legidata`.

Depuis la devbox de talos (ns `dev`) : `psql "$LEGIDATA_DATABASE_URL"`. L'entrée est ouverte par
`networkpolicy.yaml` (5432) et `../api/networkpolicy.yaml` (8000) ; la sortie et l'URI (copiée du
Secret `legidata-pg-app` dans `devbox-secrets`) sont dans `kube/systems/devbox/` de talos.

## Mot de passe de l'API

Changer le mot de passe = mettre à jour le Secret (label `cnpg.io/reload=true` déjà posé :
l'opérateur applique le changement), puis `kubectl -n legidata rollout restart deploy/legidata-api`.

## Points non vérifiés hors cluster

- Images `18.4-standard-trixie` : tag vérifié sur ghcr le 24/10, pas encore tiré par le node.
- Labels du pod d'init (`cnpg.io/cluster`) supposés couverts par la CNP : à surveiller au
  premier démarrage avec `hubble observe --namespace legidata --verdict DROPPED`.
