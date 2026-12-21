# mcp — serveur MCP de legidata

Code dans [`app/`](app/) (paquet Python `legidata_mcp`, SDK MCP officiel `mcp` v2, image
`ghcr.io/mathis-lab/legidata-mcp`). Le serveur expose la base aux modèles (Claude, l'agent de la
home du portfolio) sous forme d'**outils en lecture seule**, au-dessus de l'[API](../api/README.md) :
il ne se connecte jamais à Postgres, n'a aucun Secret, et ses réponses sont celles de l'API (le
HTML des amendements en plus, rendu en texte).

```
Claude ─OAuth─▶ mcp-legidata.mathis-garcia.fr ─▶ Pomerium (talos, mcp-auth) ─▶ legidata-mcp:8000/mcp ─▶ legidata-api ─▶ marts
```

| Outil | Route de l'API | Effet |
| ----- | -------------- | ----- |
| `etat_base` | `/api/stats` + `/api/imports` | volumes, dossiers par statut, amendements par année, fraîcheur de chaque source |
| `rechercher_dossiers` | `/api/dossiers` | recherche plein texte (tous les mots, sans casse ni accents), filtre de statut, pagination |
| `lire_dossier` | `/api/dossiers/{id}` | étapes des deux chambres, loi publiée, amendements par sort |
| `lister_amendements` | `/api/dossiers/{id}/amendements` | amendements filtrés (assemblée, sort, groupe, article, mots), triés, paginés |
| `statistiques_amendements` | `/api/dossiers/{id}/amendements/stats` | sorts, groupes, articles, auteurs, semaines, organes |
| `lire_amendement` | `/api/amendements/{id}` | dispositif et exposé en texte, opérations, article avant / après |

Tous les outils portent `readOnlyHint`. Transport : **streamable HTTP sans état** sur `/mcp`
(réponses JSON, pas de session) : un client 2025 comme un client 2026 est servi, et le pod peut
redémarrer ou passer à plusieurs réplicas sans couper une conversation.

- [`mcp.yaml`](mcp.yaml) : Deployment (1 réplica, non root, rootfs en lecture seule) + Service
  `legidata-mcp:8000`. Pas d'Ingress.
- [`networkpolicy.yaml`](networkpolicy.yaml) : entrée depuis le Pomerium des connecteurs (ns
  `mcp-auth`), l'agent de la home du portfolio (ns `portfolio`, sa CNP de sortie est dans
  `mathis-lab/fuel-watch` `systems/agent/`), la devbox et le kubelet ; sortie DNS + API du ns.

## Accès depuis Claude

Route publique dans le repo talos ([`kube/mcp-auth/`](https://github.com/mathis-lab/homelab-talos/tree/main/kube/mcp-auth)) :
`https://mcp-legidata.mathis-garcia.fr/mcp`, OAuth Google (compte autorisé seul)
porté par Pomerium, qui retire le jeton avant de relayer. Le serveur n'a donc pas d'authentification
propre : seule la CNP borne qui l'atteint.

claude.ai → Paramètres → Connecteurs → *Ajouter un connecteur personnalisé* → l'URL ci-dessus.

## Développer

```bash
uv run uvicorn legidata_api.app:app --port 8001 &        # API locale (cf. README racine)
LEGIDATA_MCP_API_URL=http://localhost:8001 uv run legidata-mcp   # MCP sur :8000/mcp
npx @modelcontextprotocol/inspector                              # client de test (http://localhost:8000/mcp)
uv run pytest kube/systems/mcp                                   # tests (API simulée)
docker build -f kube/systems/mcp/app/Dockerfile -t legidata-mcp .
```

## Vérifier

```bash
kubectl -n legidata get deploy,svc,cnp legidata-mcp
kubectl -n legidata logs deploy/legidata-mcp
# depuis la devbox : liste des outils, sans session
curl -s http://legidata-mcp.legidata.svc.cluster.local:8000/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2025-06-18' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | jq '.result.tools[].name'
```

## Dépannage

| Symptôme | Cause probable |
| -------- | -------------- |
| Outil en erreur « API legidata injoignable » | API arrêtée, ou CNP (`hubble observe --namespace legidata --verdict DROPPED`) |
| Outil en erreur « marts pas encore construits » | `db-init` + `legidata-dbt` pas encore passés |
| 502 sur `mcp-legidata.mathis-garcia.fr` | pod absent, ou CNP : Pomerium refusé (`hubble observe --namespace mcp-auth --verdict DROPPED`) |
