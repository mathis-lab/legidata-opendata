# api — API FastAPI + front Preact

Code dans [`app/`](app/) (paquet Python `legidata_api` + [`app/web/`](app/web/), une seule
image `ghcr.io/mathis-lab/legidata-api` : le front buildé est servi par l'API).

| Route | Rôle |
| ----- | ---- |
| `/healthz` | liveness (ne touche pas la base) |
| `/readyz` | readiness (`SELECT 1`, 503 sinon) |
| `/api/imports` | dernier import réussi par source (`marts.import_status`) |
| `/api/stats` | volumes (dossiers, lois, amendements), dossiers par statut, amendements par année et assemblée |
| `/api/dossiers?q=&statut=&limit=&offset=` | recherche : tous les mots de `q` dans le titre, l'intitulé, le n° de loi ou l'identifiant, sans casse ni accents ; les plus récents d'abord |
| `/api/dossiers/{id}` | fiche : dossier AN/Sénat, loi du JO (LEGI, DOLE), étapes des deux chambres, amendements par sort, scrutins publics comptés par assemblée et objet |
| `/api/dossiers/{id}/scrutins?assemblee=&objet=&limit=&offset=` | scrutins publics d'un dossier, chronologiques, paginés (200 max) ; `objet` : `amendement`, `article`, `ensemble`, `motion`, `autre` |
| `/api/dossiers/{id}/amendements?assemblee=&sort=&groupe=&division=&q=&tri=&limit=&offset=` | amendements d'un dossier, paginés (200 max), tri `ordre` (numéro), `date` ou `date_desc` ; `—` filtre les valeurs absentes |
| `/api/dossiers/{id}/amendements/stats?assemblee=` | répartition par sort, groupe, article visé, auteur, semaine de dépôt, organe d'examen (avec adoptés) |
| `/api/amendements/{id}` | fiche : auteur, groupe, avis, dispositif et exposé (HTML de la source), `operations` lues dans le dispositif (`legidata_api/dispositif.py` : remplace, insere, supprime, redige…), sous-amendements, scrutins publics qui l'ont mis aux voix, précédent / suivant dans le dossier |
| `/api/scrutins/{id}` | fiche d'un scrutin public (`an:<uid>`, `senat:<session>-<n°>`) : résultat, amendements mis aux voix, décompte par groupe, vote de chaque élu |
| `/api/docs` | OpenAPI |
| `/` | front en URL propres (tout chemin hors `/api/` et `/assets/` renvoie `index.html` ; les anciens liens `/#/…` sont réécrits) : `/` recherche, statuts et amendements par année ; `/dossier/<id>?…` fiche avec frise de la navette, statistiques et liste filtrable des amendements (filtres dans l'URL) ; `/amendement/<id>` fiche avec vue diff des modifications ; `/scrutin/<id>` fiche d'un scrutin public : hémicycle (un point par élu, coloré par vote ou par groupe), vote par groupe et par élu |

L'API se connecte avec le rôle **`legidata_api`** (lecture seule sur `marts`), via les
variables libpq `PG*` ([`api.yaml`](api.yaml), Secret `legidata-pg-api`).

- [`api.yaml`](api.yaml) : Deployment (1 réplica, non root, rootfs en lecture seule) + Service.
- [`ingress.yaml`](ingress.yaml) : **tailnet seulement**, <https://legidata.tailnet-xxxx.ts.net>
  (`tag:k8s-systems` : admins + users).
- [`networkpolicy.yaml`](networkpolicy.yaml) : entrée depuis le proxy Tailscale du ns, la
  devbox, le navigateur MCP, le [serveur MCP](../mcp/README.md) du ns, la home du portfolio
  (`/api/stats` et `/api/imports` pour ses chiffres live) et le kubelet ; sortie DNS + Postgres
  uniquement.

## Développer

```bash
uv run uvicorn legidata_api.app:app --reload          # :8000, PG* ou LEGIDATA_DATABASE_URL
cd kube/systems/api/app/web && npm install && npm run dev   # proxy /api → :8000
docker build -f kube/systems/api/app/Dockerfile -t legidata-api .
```

## Mesurer le rejeu des amendements (« git de la loi », étape 0)

`legidata_api.rejeu` rejoue en chaîne les amendements adoptés sur un texte et compare le
résultat au texte suivant (ex. texte déposé → texte de la commission). La mesure lit `marts`
avec le rôle de l'API, en lecture seule ; la liste de segments est dans `app/mesures/` :

```bash
kubectl -n legidata exec -i deploy/legidata-api -- \
  python -m legidata_api.mesure_rejeu - < kube/systems/api/app/mesures/etape0-segments.tsv
```

## Dépannage

| Symptôme | Cause probable |
| -------- | -------------- |
| `ImagePullBackOff` | Secret `ghcr-pull` absent du ns, ou image `sha-<commit>` pas encore poussée |
| `CreateContainerConfigError` | Secret `legidata-pg-api` absent |
| Pod jamais `Ready` | Postgres pas prêt, mauvais mot de passe, ou CNP (`hubble observe --namespace legidata --verdict DROPPED`) |
| `/api/imports` renvoie `[]`, `/api/dossiers` un 503 « marts pas encore construits » | `db-init` + `legidata-dbt` pas encore passés dans le cluster |
