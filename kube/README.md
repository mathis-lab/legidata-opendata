# kube/ — déploiement de legidata sur le cluster homelab

Tout ce qui tourne dans le namespace `legidata`, **code des apps compris** (même
convention que `kube/systems/<app>/` du repo [`mathis-lab/homelab-talos`](https://github.com/mathis-lab/homelab-talos)) :
chaque app a son dossier, avec ses manifests, son `README.md` et son code dans `app/`.

| Dossier | Contenu | Image |
| ------- | ------- | ----- |
| [`bootstrap/`](bootstrap/) | namespace (PSA `restricted`) + droits de la CI ; appliqué **une fois par un admin** | |
| [`systems/postgres/`](systems/postgres/README.md) | base CloudNativePG `legidata-pg`, PodMonitor, CNP | `ghcr.io/cloudnative-pg/postgresql` |
| [`systems/pipeline/`](systems/pipeline/README.md) | CLI d'ingestion + dbt (`app/`), PVC d'archive brute, CronJobs d'archivage et d'ingestion, CNP, alertes | `ghcr.io/mathis-lab/legidata-pipeline` |
| [`systems/api/`](systems/api/README.md) | API FastAPI + front Preact (`app/`), Ingress tailnet, CNP | `ghcr.io/mathis-lab/legidata-api` |
| [`systems/mcp/`](systems/mcp/README.md) | serveur MCP au-dessus de l'API (`app/`), CNP ; route publique dans talos (Pomerium) | `ghcr.io/mathis-lab/legidata-mcp` |
| [`systems/mcp-sql/`](systems/mcp-sql/README.md) | serveur MCP SQL en lecture seule sur toute la base (MCP Toolbox de Google, config seule), CNP ; route publique dans talos | `us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox` |
| [`kustomization.yaml`](kustomization.yaml) | ce que la CI applique (`kubectl apply -k kube`) | |

Ce qui reste dans le repo talos : l'opérateur CloudNativePG (`kube/cloudnative-pg/`), l'ACL
Tailscale (`tag:ci`, grant de la CI), la tuile « Legidata » de la home et la route publique du
serveur MCP et du serveur MCP SQL (`kube/mcp-auth/`, Pomerium, avec leurs tuiles).

Les règles du repo talos s'appliquent (cf. son `CLAUDE.md`) : **rien en prod qui ne soit
dans le code**, et une **validation** avant chaque changement du cluster. Ici, la
validation est le **merge de la PR** sur `main`, après lecture de son `kubectl diff`.

## Prérequis (cluster)

- Opérateur **CloudNativePG** (talos `kube/cloudnative-pg/`), **Longhorn**, **Cilium**,
  **kube-prometheus-stack**, **operator Tailscale** avec l'API server proxy
  (`k8s-operator-homelab`), priorityclass `systems-important`.
- Place sur Longhorn : 50 Gi (Postgres) + 30 Gi (archive). Au 24/10, ~130 Gi encore
  planifiables sur le node.

## Bootstrap (une fois, par un admin)

> Depuis la racine du repo, avec un kubeconfig admin (`tailscale configure kubeconfig
> k8s-operator-homelab` ou `talos/kubeconfig`).

```bash
kubectl config current-context   # vérifier la cible

# 1. Namespace + droits de la CI (groupe legidata-deployers, ns legidata seulement)
kubectl apply -f kube/bootstrap/namespace.yaml -f kube/bootstrap/rbac-deployer.yaml

# 2. Pull des images ghcr privées : recopier le secret de la devbox (PAT read:packages)
kubectl -n legidata create secret generic ghcr-pull --type=kubernetes.io/dockerconfigjson \
  --from-file=.dockerconfigjson=<(kubectl -n dev get secret ghcr-pull \
    -o go-template='{{index .data ".dockerconfigjson" | base64decode}}')

# 3. Mot de passe du rôle Postgres de l'API (lecture seule sur marts), hors git
kubectl -n legidata create secret generic legidata-pg-api --type=kubernetes.io/basic-auth \
  --from-literal=username=legidata_api --from-literal=password="$(openssl rand -base64 24)"
kubectl -n legidata label secret legidata-pg-api cnpg.io/reload=true

# 4. Mot de passe du rôle du serveur MCP SQL (lecture seule sur toute la base), hors git
kubectl -n legidata create secret generic legidata-pg-sql --type=kubernetes.io/basic-auth \
  --from-literal=username=legidata_sql --from-literal=password="$(openssl rand -base64 24)"
kubectl -n legidata label secret legidata-pg-sql cnpg.io/reload=true
```

La CI n'a **aucun droit** sur les Secrets, le RBAC ni les namespaces : tout changement de
`bootstrap/` repasse par un admin.

## CI : mise en place (une fois)

Le workflow [`ci.yml`](../.github/workflows-desactives/ci.yml) rejoint le tailnet avec un nœud
éphémère `tag:ci` ([`tailnet-kubectl`](../.github/actions/tailnet-kubectl/action.yml)) ;
l'API server proxy de l'operator l'impersonne dans le groupe `legidata-deployers`.
Aucune clé Kubernetes ni secret Tailscale longue durée : GitHub prouve son identité par
OIDC (identité fédérée).

**Côté Tailscale**

1. ACL (repo talos, `kube/tailscale/acl-policy.jsonc`) : `tag:ci` (owner
   `group:homelab-admins`) et le grant `tag:ci` → `tag:k8s-operator` `tcp:443` avec
   `impersonate.groups: ["legidata-deployers"]`.
2. Admin console → **Settings → Trust credentials → + Credential → OpenID Connect** :
   - issuer **GitHub** (`https://token.actions.githubusercontent.com`) ;
   - subject `repo:mathis-lab@79007777/*` : GitHub met les **ID immuables** du compte et
     du repo dans le claim `sub` (ex. `repo:mathis-lab@79007777/legidata@1432422143:pull_request`),
     un subject `repo:mathis-lab/…` ne correspond donc jamais. Ce joker couvre tous les repos
     du compte (PR et `main`) ; pour legidata seul : `repo:mathis-lab@79007777/legidata@1432422143:*` ;
   - scope **Auth Keys : write**, tag **`tag:ci`**.
   Noter le **Client ID** et l'**Audience** affichés.

**Côté GitHub** (`mathis-lab/legidata-opendata` → Settings)

**Secrets and variables → Actions** : `TS_OAUTH_CLIENT_ID` (Client ID) et `TS_AUDIENCE`
(Audience).

## Déployer

- **PR** : le job `diff` publie `kubectl diff -k kube` dans le résumé du run (rien n'est écrit).
- **Merge sur `main`** (= la validation) : build des images `sha-<commit>`, puis le job
  `deploy` lance :

  ```bash
  sed -i "s/newTag: latest/newTag: sha-<commit>/" kube/kustomization.yaml
  kubectl diff -k kube
  kubectl apply -k kube
  kubectl wait cluster.postgresql.cnpg.io/legidata-pg --for=condition=Ready --timeout=10m
  kubectl rollout status deploy/legidata-api --timeout=5m
  kubectl rollout status deploy/legidata-mcp --timeout=5m
  kubectl rollout status deploy/legidata-mcp-sql --timeout=5m
  ```

- **À la main** (même résultat, avec `latest`) : `kubectl apply -k kube`.

Impact d'un déploiement : rolling update de l'API et des serveurs MCP (1 réplica : quelques
secondes d'indisponibilité) ; un changement de `systems/postgres/cluster.yaml` peut redémarrer
l'instance Postgres (l'opérateur le fait seul, cf. son README).

**Retour arrière** : relancer le job `deploy` d'un run précédent (Actions → run → *Re-run
jobs*), ou `git revert` + merge.

## Vérifier

```bash
kubectl -n legidata get cluster,pods,svc,pvc,ingress,cnp
kubectl -n legidata logs deploy/legidata-api
curl -s https://legidata.tailnet-xxxx.ts.net/readyz   # depuis le tailnet
```

## Désinstaller

> ⚠️ Supprimer le Cluster ou le PVC `legidata-archive` **détruit les données** ; l'archive
> contient des deltas DILA qui ne sont plus téléchargeables.

```bash
kubectl delete -k kube
kubectl delete -f kube/bootstrap/rbac-deployer.yaml -f kube/bootstrap/namespace.yaml
```
