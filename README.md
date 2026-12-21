# Legidata

Base de données de **tout ce qui passe au Parlement** (textes déposés, amendements,
votes, commissions, adoptés ou non) **reliée au droit qui en sort** (Journal officiel,
versions de chaque article), construite **uniquement depuis les sources officielles**,
et une app de visualisation déployée sur le cluster homelab.

> Ce dépôt est une **copie publique en lecture seule** du dépôt privé qui alimente et
> déploie Legidata sur mon cluster Kubernetes
> ([homelab-talos](https://github.com/mathis-lab/homelab-talos)). Les workflows GitHub
> Actions sont gardés à titre d'exemple dans
> [`.github/workflows-desactives/`](.github/workflows-desactives/) : ils ne s'exécutent pas ici.


## Sources

| Source | Éditeur | Contenu | Format |
| ------ | ------- | ------- | ------ |
| Dosleg | Sénat | textes déposés au Sénat, dossiers législatifs | dump PostgreSQL |
| Ameli | Sénat | amendements de séance et de commission, avec leur sort | dump PostgreSQL |
| data.assemblee-nationale.fr | Assemblée nationale | dossiers, amendements, scrutins, acteurs, organes | JSON / XML zippés |
| DOLE | DILA | dossiers législatifs des lois publiées (pont Parlement → JO) | XML |
| JORF | DILA | textes publiés au Journal officiel | XML, dump + deltas |
| LEGI | DILA | versions de chaque article, codes et lois | XML, dump + deltas |
| www.assemblee-nationale.fr, www.senat.fr | AN, Sénat | texte des projets et propositions amendés (absent de l'open data), pour l'avant / après des amendements ; archivé, chargement à venir | HTML, un document toutes les 5 s |

Historique : aussi loin que chaque source le permet. Le registre fait foi :
`uv run legidata sources` ([`kube/systems/pipeline/app/src/legidata/sources/`](kube/systems/pipeline/app/src/legidata/sources/__init__.py)).

## Architecture

```mermaid
flowchart LR
    src[(Sources officielles<br/>Sénat · Assemblée · DILA)] -->|legidata archive| arch[(Archive brute<br/>PVC, rejouable)]
    arch -->|legidata ingest| raw[(PostgreSQL CNPG<br/>raw_an · raw_senat · raw_dila)]
    raw -->|dbt build, testé| stg[staging]
    stg --> int[intermediate<br/>correspondances entre sources]
    int --> marts[(marts)]
    marts -->|lecture seule| api[API FastAPI]
    api --> web[Front Preact]
    api --> mcp[Serveur MCP<br/>agents IA]
```

Organisation calquée sur le repo du cluster ([`mathis-lab/homelab-talos`](https://github.com/mathis-lab/homelab-talos)) :
**`kube/systems/<app>/`** = manifests + `README.md` + code de l'app dans `app/`.

| Dossier | Rôle | Image |
| ------- | ---- | ----- |
| [`kube/`](kube/README.md) | déploiement : bootstrap, `kustomization.yaml`, mise en place de la CI | |
| [`kube/systems/postgres/`](kube/systems/postgres/README.md) | base CloudNativePG `legidata-pg` | `ghcr.io/cloudnative-pg/postgresql` |
| [`kube/systems/pipeline/`](kube/systems/pipeline/README.md) | CLI `legidata` (ingestion, `db-init`), registre des sources, dbt, archive brute | `ghcr.io/mathis-lab/legidata-pipeline` |
| [`kube/systems/api/`](kube/systems/api/README.md) | API FastAPI (lecture seule sur `marts`) + front Preact, Ingress tailnet | `ghcr.io/mathis-lab/legidata-api` |
| [`kube/systems/mcp/`](kube/systems/mcp/README.md) | serveur MCP (outils en lecture seule au-dessus de l'API), connecteur Claude via le Pomerium de talos | `ghcr.io/mathis-lab/legidata-mcp` |

Python : un **workspace uv** (un paquet par app, un seul `uv.lock` à la racine).

## Développer en local

Prérequis : [uv](https://docs.astral.sh/uv/), Node 22+, Docker.

```bash
docker compose up -d                       # Postgres 18 sur 127.0.0.1:5432
export LEGIDATA_DATABASE_URL=postgresql://legidata:legidata@localhost:5432/legidata

uv sync --all-packages                     # venv + dépendances épinglées (uv.lock)
uv run legidata sources                    # registre des sources
uv run legidata db-init                    # schémas raw_*, meta, marts

DBT=kube/systems/pipeline/app/dbt          # variables PG* lues par profiles.yml, défauts = compose
uv run dbt build --project-dir $DBT --profiles-dir $DBT

# API sur :8000, puis le front avec rechargement à chaud (proxy /api → :8000)
uv run uvicorn legidata_api.app:app --reload
cd kube/systems/api/app/web && npm install && npm run dev
```

Vérifications (les mêmes qu'en CI) :

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd kube/systems/api/app/web && npm run build
```

## CI/CD

[`.github/workflows-desactives/ci.yml`](.github/workflows-desactives/ci.yml) : lint, typage, tests et `dbt build`
(service Postgres), build des deux images (push sur ghcr seulement sur `main`, tags
`latest` et `sha-<commit>`), `kubectl diff` sur chaque PR, et sur `main` un **déploiement
déclenché par le merge** (validé par la lecture du `kubectl diff` de la PR) via le tailnet. Mise en place et
détails : [`kube/README.md`](kube/README.md).
