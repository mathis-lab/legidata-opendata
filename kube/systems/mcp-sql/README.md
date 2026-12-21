# mcp-sql — serveur MCP SQL de legidata (lecture seule)

Requêtes SQL libres sur **toute la base** (`raw_*`, `meta`, `staging`, `marts`) depuis Claude,
sans pod éphémère ni devbox : explorer une source brute, vérifier un modèle dbt, suivre un
chargement. Complète le [serveur MCP métier](../mcp/README.md), qui ne lit que l'API.

Serveur : **MCP Toolbox for Databases** de Google ([`googleapis/mcp-toolbox`](https://github.com/googleapis/mcp-toolbox),
Apache 2.0), image officielle `us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:1.14.0`,
aucun code ici. Choisi parce qu'il est maintenu (release toutes les deux semaines), parle
streamable HTTP sur `/mcp` et se configure par un fichier. Le serveur de référence
`@modelcontextprotocol/server-postgres` est archivé, et sa « lecture seule » par transaction se
contournait ; `postgres-mcp` (Crystal DBA) n'a plus de release depuis mai 2025.

```
Claude ─OAuth─▶ mcp-legidata-sql.mathis-garcia.fr ─▶ Pomerium (talos, mcp-auth) ─▶ legidata-mcp-sql:8000/mcp ─▶ legidata-pg-r (rôle legidata_sql)
```

| Outil | Effet |
| ----- | ----- |
| `execute_sql` | une instruction SQL (`SELECT`, `WITH`, `EXPLAIN`, `SHOW`…), lignes en JSON |
| `list_schemas` / `list_tables` / `list_views` / `list_indexes` | structure (colonnes, contraintes, index, commentaires) |
| `list_table_stats` | volumes, lectures séquentielles / par index, vacuum |
| `list_active_queries` | requêtes en cours (ingestion, dbt, API) |
| `database_overview` | version, taille, connexions |

Outils définis dans [`tools.yaml`](tools.yaml) (ConfigMap `legidata-mcp-sql`, généré par
[`../../kustomization.yaml`](../../kustomization.yaml)).

## Lecture seule : où elle tient

1. **Le rôle `legidata_sql`** ([`../postgres/cluster.yaml`](../postgres/cluster.yaml), géré par
   CNPG) : membre de `pg_read_all_data` (SELECT sur toutes les tables, présentes et futures) et
   `pg_read_all_stats`, rien d'autre. Il ne possède aucun objet et PostgreSQL 18 ne donne plus
   `CREATE` sur `public` : il ne peut rien écrire, quelle que soit la requête.
2. **Une instruction par appel** (protocole étendu de pgx) : pas de `SELECT 1; DELETE …`.
3. **Garde-fous de session** (`options` de la connexion) : `default_transaction_read_only`,
   `statement_timeout` 60 s, `lock_timeout` 5 s. Un `SET` peut les lever : ils protègent la base
   d'une requête trop lourde, pas d'un appel malveillant. `connectionLimit: 5` sur le rôle, 3 dans le
   pool du serveur.
4. **Accès** : Pomerium, OAuth Google, compte autorisé seul ; la CNP n'accepte que lui
   (et la devbox). Chaque appel est journalisé par Pomerium avec sa requête SQL
   (`mcp-tool-parameters`).

Les données sont publiques (open data). Ce que Claude lit part chez Anthropic avec la conversation.

> ⚠️ `execute_sql` renvoie **toutes** les lignes (pas de plafond dans Toolbox) : un `SELECT *` sans
> `LIMIT` sur une table brute remplit la mémoire du pod (limite 512 Mi → OOM, redémarrage). La base
> n'en souffre pas au-delà de 60 s. La description de l'outil demande un `LIMIT`.

## Prérequis (une fois, par un admin)

Le Secret du rôle, **avant** le merge qui déploie ce dossier (sinon le pod reste en
`CreateContainerConfigError` et le job `deploy` échoue sur son `rollout status`) :

```bash
kubectl -n legidata create secret generic legidata-pg-sql --type=kubernetes.io/basic-auth \
  --from-literal=username=legidata_sql --from-literal=password="$(openssl rand -base64 24)"
kubectl -n legidata label secret legidata-pg-sql cnpg.io/reload=true
```

Puis, dans le repo talos : route Pomerium, listener du Gateway, DNS
`mcp-legidata-sql.mathis-garcia.fr` et tuile (`kube/mcp-auth/README.md` § *Ajouter un serveur MCP*).

## Déployer

Par la CI au merge (`kubectl apply -k kube`). Impact : un pod de plus ; l'opérateur crée le rôle
`legidata_sql` sans redémarrer Postgres.

## Accès depuis Claude

claude.ai → Paramètres → Connecteurs → *Ajouter un connecteur personnalisé* →
`https://mcp-legidata-sql.mathis-garcia.fr/mcp` → connexion Google.

## Vérifier

```bash
kubectl -n legidata get deploy,svc,cnp -l app.kubernetes.io/name=legidata-mcp-sql
kubectl -n legidata get cm | grep legidata-mcp-sql
kubectl -n legidata logs deploy/legidata-mcp-sql
kubectl -n legidata get cluster legidata-pg -o jsonpath='{.status.managedRolesStatus}' | jq
# depuis la devbox : appel d'outil
curl -s http://legidata-mcp-sql.legidata.svc.cluster.local:8000/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2025-06-18' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | jq '.result.tools[].name'
# écriture refusée (attendu : « cannot execute … in a read-only transaction » ou « permission denied »)
psql "postgres://legidata_sql:<mdp>@legidata-pg-r.legidata/legidata?sslmode=require" \
  -c 'CREATE TABLE marts.x (i int)'
```

## Dépannage

| Symptôme | Cause probable |
| -------- | -------------- |
| Pod en `CreateContainerConfigError` | Secret `legidata-pg-sql` absent |
| `password authentication failed` | rôle pas encore créé ou mot de passe pas rechargé : `managedRolesStatus` du Cluster |
| `canceling statement due to statement timeout` | requête > 60 s : ajouter un filtre, un `LIMIT`, ou passer par la devbox |
| Pod `OOMKilled` | réponse trop grosse : `LIMIT` |
| 502 sur `mcp-legidata-sql.mathis-garcia.fr` | pod absent, ou CNP (`hubble observe --namespace mcp-auth --verdict DROPPED`) |

## Mettre à jour

Bump de l'image = changement dédié : lire le
[CHANGELOG](https://github.com/googleapis/mcp-toolbox/blob/main/CHANGELOG.md) (format de
`tools.yaml`, types d'outils), changer le tag dans `mcp-sql.yaml`.

## Désinstaller

Retirer les deux manifests et le `configMapGenerator` de `../../kustomization.yaml`, le rôle de
`../postgres/cluster.yaml` (`ensure: absent` d'abord, pour que l'opérateur le supprime), puis :

```bash
kubectl -n legidata delete deploy,svc,cnp legidata-mcp-sql
kubectl -n legidata delete secret legidata-pg-sql
```

(la CI applique sans prune). Dans talos : route, listener, DNS et tuile.

## Points non vérifiés hors cluster

- Tag `toolbox:1.14.0` de l'image : version publiée le 2026-10-08 (CHANGELOG), registre Google
  injoignable d'ici.
- `inRoles` vers les rôles prédéfinis `pg_read_all_data` / `pg_read_all_stats` : pris en charge par
  CNPG d'après sa doc (exemple avec `pg_monitor`), pas testé sur ce cluster.
- `options=-c …` transmis par pgx comme paramètre de démarrage : comportement documenté de pgx, pas
  testé ici.
