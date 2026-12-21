# CLAUDE.md — guide de travail sur legidata

Base du parcours parlementaire et des versions des lois + app de visualisation.

## Décisions (ne pas rouvrir sans demande)

- **Sources officielles uniquement** : Sénat (data.senat.fr), Assemblée
  (data.assemblee-nationale.fr), DILA (echanges.dila.gouv.fr) ; et, pour le texte des
  projets et propositions absent de leur open data, les sites www.senat.fr et
  www.assemblee-nationale.fr (un document à la fois, lentement) ; de même pour les
  amendements AN des 15e et 16e législatures, un par un à 1 requête/s au plus, leurs zips
  étant tronqués sur le serveur de l'AN (décision du 2026-10-27). Un projet tiers qui
  republie ces données (Tricoteuses / Canutes…) n'est **jamais** une source ; son code
  peut inspirer un parseur si sa licence le permet.
  `kube/systems/pipeline/app/tests/test_sources.py` le garde.
- **Historique maximal** pour chaque source.
- **Pas de votes en commission** (non nominatifs) : on garde le sort des amendements et
  des textes de commission.
- **Exposition** : tailnet d'abord, ouverture publique plus tard.
- **PostgreSQL via CloudNativePG** (opérateur dans `mathis-lab/homelab-talos`, `kube/cloudnative-pg/`).

## Règles

- **Brut d'abord, liaison ensuite** : `legidata ingest` charge une source telle que
  publiée dans son schéma `raw_*` et journalise dans `meta.import_run` ; toute
  transformation et toute correspondance entre sources se fait dans **dbt**, testée.
- **Archive brute** (`legidata archive`, `LEGIDATA_ARCHIVE_DIR`) : chaque fichier DILA
  (dump global, deltas) est gardé pour toujours, car les deltas disparaissent du serveur ;
  les instantanés Sénat / AN gardent une version par changement de contenu, élaguée
  (7 dernières + 1 par mois). Ingestion **idempotente** et rejouable depuis l'archive.
- **L'API ne lit que `marts`** (rôle SQL en lecture seule).
- **Versions épinglées** partout (`pyproject.toml` + `uv.lock`, `package.json` exact,
  images Docker taguées). Un bump = un changement dédié.
- **Secrets hors git** ; en cluster, l'URI Postgres vient du Secret généré par CNPG.
- **Organisation** : `kube/systems/<app>/` = manifests + `README.md` + code dans `app/`
  (convention du repo talos). Workspace uv : un paquet par app, un `uv.lock` à la racine.
- Le **déploiement** se fait depuis ce repo (`kubectl apply -k kube`) et suit le `CLAUDE.md`
  de `mathis-lab/homelab-talos` : rien en prod qui ne soit dans le code, validation avant toute
  commande qui modifie le cluster. En CI, cette validation est le merge de la
  PR, après lecture de son `kubectl diff`. Restent dans talos : l'opérateur CNPG, l'ACL
  Tailscale (`tag:ci`), la tuile de la home et la route Pomerium du serveur MCP.
- La CI n'a de droits que dans le ns `legidata`, sans Secrets ni RBAC : `kube/bootstrap/`
  et les Secrets passent par un admin (`kube/README.md`).

## Avant de pousser

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
uv run dbt build --project-dir kube/systems/pipeline/app/dbt \
  --profiles-dir kube/systems/pipeline/app/dbt          # avec docker compose up -d
cd kube/systems/api/app/web && npm run build
kubectl kustomize kube > /dev/null                      # manifests valides
```

Signaler ce qui n'a pas pu être vérifié (format réel d'une source, volumes).
