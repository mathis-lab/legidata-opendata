# pipeline — ingestion des sources officielles + dbt

Code dans [`app/`](app/) (paquet Python `legidata`, image `ghcr.io/mathis-lab/legidata-pipeline`) :

- `legidata sources` : registre des sources (Sénat Dosleg et Ameli, AN, DILA DOLE, JORF,
  LEGI) ; `tests/test_sources.py` refuse tout éditeur non officiel ;
- `legidata db-init` : schémas `raw_*`, `meta.import_run`, `marts` et droits du rôle de
  l'API (idempotent) ;
- `legidata archive <source>…` : télécharge dans l'archive brute ce qui n'y est pas encore
  ([`archive.py`](app/src/legidata/archive.py)) ;
- `legidata archive-textes` : archive le texte des projets et propositions de loi (textes
  amendés d'abord, puis chaque version déposée, de commission ou adoptée), depuis
  www.assemblee-nationale.fr et www.senat.fr
  ([`textes.py`](app/src/legidata/textes.py)) ;
- `legidata archive-unitaires` : archive un par un les amendements AN des 15e et 16e
  législatures, dont les zips sont tronqués sur le serveur de l'AN
  ([`unitaires.py`](app/src/legidata/unitaires.py)) ; `legidata archive an` ne tente plus ces
  deux zips (`AN_EXCLUS`) ;
- `legidata ingest <source>…` : charge la dernière version archivée dans son schéma `raw_*`
  (Sénat : [`senat.py`](app/src/legidata/senat.py), AN : [`an.py`](app/src/legidata/an.py), DILA : [`dila.py`](app/src/legidata/dila.py),
  amendements AN unitaires : [`unitaires.py`](app/src/legidata/unitaires.py), textes :
  [`pages.py`](app/src/legidata/pages.py)) ;
- [`app/dbt/`](app/dbt/) : `staging` → `intermediate` → `marts`.

Manifests :

- [`archive-pvc.yaml`](archive-pvc.yaml) : PVC `legidata-archive` (30 Gi) où chaque fichier
  téléchargé est gardé avant chargement. **Ne jamais le supprimer** : les deltas DILA
  disparaissent du serveur au bout de ~10 mois.
- [`archive-cronjobs.yaml`](archive-cronjobs.yaml) : un CronJob d'archivage par éditeur
  (heure de Paris) : DILA à 23 h 30, Sénat à 4 h, AN à 5 h, textes amendés à 6 h, amendements AN unitaires
  chaque heure à h 10. PVC monté
  sur `/archive`, sans accès à Postgres.
- [`archive-networkpolicy.yaml`](archive-networkpolicy.yaml) : sortie DNS + HTTPS vers
  `echanges.dila.gouv.fr`, `data.senat.fr`, `data.assemblee-nationale.fr`, et les sites
  `www.senat.fr` / `www.assemblee-nationale.fr` pour le texte des projets et propositions.
- [`archive-alerts.yaml`](archive-alerts.yaml) : `LegidataArchiveStale` (aucun succès depuis
  36 h) ; les échecs de Job sont déjà couverts par `KubeJobFailed`.
- [`ingest-cronjobs.yaml`](ingest-cronjobs.yaml) : `legidata-ingest-dila` à 2 h,
  `legidata-ingest-senat` à 5 h et `legidata-ingest-an` à 7 h 30 (AN, amendements unitaires puis pages de textes, après l'archivage), PVC en lecture seule, URI Postgres du
  Secret `legidata-pg-app`.
- [`ingest-networkpolicy.yaml`](ingest-networkpolicy.yaml) : sortie DNS + Postgres seulement.
- [`dbt-cronjob.yaml`](dbt-cronjob.yaml) : `legidata-dbt` à 9 h 30, `dbt build` (modèles + tests)
  avec le rôle `legidata` (clés `uri` et `host`/`port`/`user`/`password`/`dbname` du Secret
  `legidata-pg-app`) ; `legidata-dbt-modeles` toutes les 10 min, le même build seulement si les
  modèles ont changé ; même CNP que l'ingestion.
- L'alerte `LegidataArchiveStale` couvre aussi les CronJobs `legidata-ingest-*` et `legidata-dbt`.

## Archive brute

Ce que fait `legidata archive`, source par source :

| Source | Découverte | Rangement | Ce qui est gardé |
| ------ | ---------- | --------- | ---------------- |
| `dila-legi`, `dila-jorf`, `dila-dole` | listing `OPENDATA/<FONDS>/`, tous les `.tar.gz` | `dila/<fonds>/<nom publié>` | **tout, pour toujours** (dump global + chaque delta) |
| `senat-dosleg`, `senat-ameli` | `data.senat.fr/data/<base>/<base>.zip` | `senat/<base>/<AAAAMMJJTHHMMSSZ>.zip` | une version quand le contenu change |
| `an` | parcours du site (300 pages max, liens `http://` lus en `https://`), zips `static/openData/repository/<lég.>/{loi,amo,vp/reunions}/…` (dossiers, amendements, scrutins, acteurs, organes, réunions ; ni questions ni débats), 14e législature et suivantes, XML de préférence | `an/<lég.>/<chemin>/<format>/<horodatage>.<format>.zip` | idem |
| textes de loi (`archive-textes`) | inventaire tiré de l'archive : textes visés par les amendements AN (`texteLegislatifRef`) et Ameli (`amd.txtid` → `txt_ameli`), puis versions des textes de loi : documents AN des dossiers législatifs (`denominationStructurelle` « … de loi », uid en `B`, `BTC`, `BTA`) et textes Dosleg (`texte.texurl` en `ppl`, `pjl`, `tas<AA>-<num>.html`) ; URL : AN 15e+ `/dyn/opendata/<uid>.html`, AN 14e pages `.asp` (`projets/pl…`, `propositions/pion…`, `ta-commission/r…-a0`, `ta/ta…`), Sénat `/leg/<pjl\|ppl\|ppr\|tas><AA>-<num>.html` | `textes/<an\|senat>/<clé>.html.gz` | une fois par texte ; 404 noté dans `textes/absents.json`, retenté après 30 jours |
| amendements AN unitaires (`archive-unitaires`) | listes quotidiennes `www.assemblee-nationale.fr/dyn/opendata/list-publication/publication_<AAAA-MM-JJ>.csv` du 27/04/2020 au 31/07/2024, puis chaque amendement 15e / 16e qu'elles citent : `/dyn/opendata/<uid>.xml` | `an-unitaires/listes/publication_<date>.csv.gz`, `an-unitaires/<lég.>/<uid sans N…>/<uid>.xml.gz` | une fois par liste et par amendement ; 404 noté dans `an-unitaires/absents.json`, retenté après 30 jours |

- **Textes de loi** : sites des assemblées, pas de l'open data. Un document à la fois,
  5 s entre deux requêtes, 5 h au plus par passage (`--budget`) : les textes amendés
  (~1 450 AN + ~4 400 Sénat) passent d'abord ; les autres versions (~11 500 AN depuis la
  14e législature, ~13 000 Sénat listés par Dosleg) suivent sur une dizaine de nuits. Code de sortie 1 si
  plus d'échecs que de succès (site changé, réseau coupé) ; un échec isolé est retenté la
  nuit suivante. Les formats des URL de la 14e législature autres que `ta-commission` sont
  déduits, pas encore vérifiés : les 404 le diront (`absents.json`).
- **Amendements AN unitaires** : les zips d'amendements de la 15e et de la 16e (XML comme
  JSON) sont coupés par le serveur de l'AN entre 3 et 55 Mo, `Range` compris (constaté le
  27/10/2026, aussi hors du cluster). L'AN publie chaque amendement seul, et chaque jour la
  liste de ce qu'elle a publié ; ces listes existent depuis fin avril 2020 et la 15e entière
  y a été republiée le 30/09/2020. Une requête par seconde au plus (choix de Mathis du
  27/10/2026, le robots.txt demande 30 s), recul de 30 s à 15 min sur 403 / 429 / 5xx /
  coupure, passage arrêté (code 1) après 8 échecs d'affilée. 50 min par passage, chaque
  heure : un passage interrompu reprend au suivant, sans relance à la main. Premier
  passage complet : environ une semaine (~600 000 amendements, ~3 Go).
- **Immuable** (DILA) : un fichier listé et absent est téléchargé ; un fichier disparu du
  serveur reste dans l'archive.
- **Instantané** (Sénat, AN) : un `HEAD` compare ETag / Last-Modified / taille à la dernière
  version ; sinon le fichier est téléchargé et gardé seulement si son sha256 change. Élagage :
  les 7 dernières versions + la première de chaque mois. Chaque version contient tout
  l'historique de la base, et garder chaque nuit d'Ameli ou de l'AN coûterait ~200 Go/an.
- Chaque fichier a sa fiche `<fichier>.json` (URL, date, taille, sha256, en-têtes HTTP).
  Écriture atomique (`.part` puis renommage) : un fichier présent est complet.
- Coupures (CDN de l'AN sur les zips de 400 Mo et plus) : reprise `Range` jusqu'à 12 fois (attente croissante, 5 min au plus, 5xx compris ; 3 reprises d'affilée sans un octet : nouveau départ avec `Cache-Control: no-cache`) ;
  au-delà, le morceau reçu reste sur le PVC (`<fichier>.part` + `.part.meta`, nom fixe
  `en-cours.<ext>.part` pour un instantané) et le passage suivant le reprend.
- Seuls les hôtes officiels sont joignables, redirections comprises (`OFFICIAL_HOSTS`).

Volume attendu : ~10 Go au premier passage, puis ~4 Go/an de deltas DILA et ~6 Go/an de
versions mensuelles Sénat + AN. Le PVC (30 Gi) s'agrandit à chaud.

## Opérer l'archivage

```bash
kubectl -n legidata get cronjobs,jobs -l app.kubernetes.io/name=legidata-archive
kubectl -n legidata logs job/<job>
# Lancer un passage tout de suite (crée un Job : modifie le cluster)
kubectl -n legidata create job --from=cronjob/legidata-archive-dila archive-dila-manuel
```

En local : `LEGIDATA_ARCHIVE_DIR=./archive uv run legidata archive dila-dole`.

Textes amendés : `kubectl -n legidata create job --from=cronjob/legidata-archive-textes
archive-textes-manuel` ; en local, `uv run legidata archive-textes --limite 5` (5 textes
non archivés au plus, pour un essai).

## Ingestion brute

`legidata ingest` charge la **dernière version archivée** (jamais le réseau) et journalise
chaque passage dans `meta.import_run` (`archive` = chemin dans l'archive). En mode
`incremental` (défaut), une version déjà chargée avec succès est sautée ; `--mode full`
recharge.

**Sénat** (`senat-dosleg`, `senat-ameli`) : les dumps sont des `pg_dump` en SQL brut
(PostgreSQL 8.4, Ameli en LATIN1). On ne les exécute pas : le flux est lu ligne à ligne, chaque
`CREATE TABLE` devient `raw_senat.<base>_<table>` (types d'origine, sans séquences, index ni
contraintes) et chaque bloc `COPY … FROM stdin` y est versé tel quel, Postgres convertissant
depuis l'encodage du dump. Le reste (`SET`, `DROP`, `ALTER`, `CREATE INDEX`…) est ignoré.

- **Une transaction par source** : un dump tronqué ou illisible laisse le chargement
  précédent en place (passage `failed` dans `meta.import_run`).
- Table aux mêmes colonnes : `TRUNCATE` puis `COPY`, les vues dbt qui en dépendent restent.
  Colonnes changées : la table est recréée (`DROP … CASCADE`, dbt reconstruit ses vues).
  Table disparue du dump : supprimée.

**AN** (`an`) : pour chaque jeu archivé (`an/<lég.>/<chemin>/<format>/`), la dernière version
remplace ses lignes dans `raw_an.document` (une ligne par objet : `uid`, `tag`, XML d'origine
dans `xml`, lu par dbt avec `xpath()`). Un objet est l'élément le plus haut qui porte un
`<uid>` (dossier, acteur, organe, scrutin, amendement, réunion) : un mandat reste dans son
acteur. Un zip peut contenir un fichier par objet (15e et suivantes) ou un seul gros fichier
(14e) : le découpage se fait en flux (`lxml.iterparse`), mémoire bornée. Un jeu publié
seulement en JSON donne une ligne par fichier (`json`). Une transaction et un passage
`meta.import_run` par jeu ; un jeu en échec garde sa version précédente.

**DILA** (`dila-dole`, `dila-legi`, `dila-jorf`) : on rejoue le dernier dump global puis ses
deltas, dans l'ordre, dans `raw_dila.document` (une ligne par fichier XML ; clé = fonds +
chemin dans l'arborescence DILA, sans le dossier daté des deltas ; `id` = LEGIARTI…,
JORFTEXT… ; `kind` = article, version, struct, section_ta… ; XML d'origine en texte, casté
en `xml` par dbt). Le global remplace tout le fonds ; un delta ajoute ou remplace ses
fichiers puis supprime ceux de `liste_suppression_<fonds>.dat`. Une transaction et un
passage `meta.import_run` par tar.gz ; arrêt au premier échec (un delta ne s'applique que
sur l'état qui le précède), repris au passage suivant. Un nouveau global, ou `--mode full`,
fait tout rejouer.

**Textes** (`textes-an`, `textes-senat`) : chaque page archivée (`textes/<an|senat>/`) est
découpée en blocs dans l'ordre de lecture (paragraphe, cellule, titre… : texte, balise, classe,
`id`, `data-pastille`) dans `raw_textes.bloc`, une ligne par page dans `raw_textes.page`. Aucune
interprétation : repérer les articles et numéroter les alinéas revient à dbt. Le texte d'un
élément va au bloc le plus proche qui le contient ; scripts, styles, `nav`, `header`, `footer`
sont ignorés (pas `form` : le Sénat y met son tableau à pastilles). Tout est rechargé à chaque
passage, une transaction par assemblée.

```bash
kubectl -n legidata get cronjobs,jobs -l app.kubernetes.io/name=legidata-ingest
kubectl -n legidata create job --from=cronjob/legidata-ingest-senat ingest-senat-manuel
kubectl -n legidata create job --from=cronjob/legidata-ingest-an ingest-an-manuel
kubectl -n legidata create job --from=cronjob/legidata-ingest-dila ingest-dila-manuel
```

En local : `LEGIDATA_ARCHIVE_DIR=./archive uv run legidata ingest senat-dosleg senat-ameli an dila-dole`.

## Liaison (dbt)

`raw_*` → `staging` (une vue ou table par objet source, XML lu avec `xpath()`, colonnes Sénat
nettoyées) → `intermediate` (correspondances) → `marts` (tables lues par l'API).

| Mart | Une ligne par | Clés de liaison |
| ---- | ------------- | --------------- |
| `marts.dossier` | dossier législatif, AN et Sénat fusionnés | AN `titreDossier/senatChemin` → signet Sénat ; Sénat `loi.url_an` → uid AN ou `titreChemin` (colonne `lien_an_senat` : `an`, `senat` ou `an+senat`) |
| `marts.loi` | loi publiée au JO (DILA JORF, `NATURE=LOI`) | NOR (AN `PROM-PUB` ou Sénat `url_jo`), puis numéro de loi, puis `cidTexte` Sénat (`lien_dossier`) ; LEGI par `CID`, DOLE par `ID_TEXTE_1` |
| `marts.etape` | étape de la navette | AN : actes de premier niveau (`AN1`, `SN1`, `CMP`, `PROM`…) ; Sénat : lectures × assemblée (`lecass`). Dates passées seulement (un acte ou une séance programmés vont dans `date_prevue`), début au dépôt |
| `marts.amendement` | amendement (séance et commission) | AN : texte → dossier ; Sénat (Ameli) : `txt_ameli.doslegsignet` ; `texte_cle` = page du texte amendé, `alinea` = Ameli `amd.alinea` ou premier « alinéa N » du dispositif |
| `marts.alinea` | alinéa d'un article d'un texte amendé | (`assemblee`, `texte_cle`, `article`, `alinea`) ↔ amendement (`division`, `alinea`) |
| `marts.texte_version` | version officielle du texte d'un dossier de loi (déposé, transmis, commission, adopté, promulgué), dans l'ordre de la navette | AN : documents `denominationStructurelle` *loi* (`B`, `BTC`, `BTA`), lecture et date par l'acte qui les cite (texte de commission : rapport de même numéro) ; textes du Sénat → signet Dosleg par numéro + session ; loi au JO depuis `marts.loi`. `parent_version_id` = version précédente du dossier |
| `marts.scrutin` | scrutin public de séance (AN 14e législature →, Sénat session 2006 →) | AN : `objet/dossierLegislatif` (17e), sinon dossier des amendements reliés, sinon texte nommé dans l'objet comparé aux titres des documents AN (`int_an_scrutin_dossiers`, votes solennels, 14e législature), sinon seul dossier à l'ordre du jour de la séance (`reunion`) ; Sénat : `scr.code` → `date_seance` → `lecass` → `loi.signet`, scrutins de `votsen` absents de `scr` recréés sans date ni dossier |
| `marts.vote` | vote d'un élu à un scrutin | AN : `decompteNominatif` (groupe du jour du vote) ; Sénat : `votsen` × groupe des signatures d'amendements (`amdsen`) autour du jour du vote (`int_senat_groupes`), sinon `sen_ameli` (groupe actuel) |
| `marts.scrutin_groupe` | groupe à un scrutin (effectif, position majoritaire) | AN : `ventilationVotes/…/groupe` (`nombreMembresGroupe`, `positionMajoritaire`) ; Sénat : votes comptés par groupe |
| `marts.scrutin_amendement` | amendement mis aux voix par un scrutin | Sénat : `amescr` (n° publié) ; AN : n° lus dans l'objet du scrutin, départagés par dossier ou date de sort (`indice`) |

Alinéas (`int_textes__alineas`) : un article va de son titre (« Article 3 bis (nouveau) »,
seul dans son bloc) au titre suivant ou à la première coupure (titre, chapitre, « Délibéré en
séance publique », « © Assemblée nationale », notes, boutons de partage du Sénat). Les mentions
« (Non modifié) », « (Supprimé) » ne sont pas des alinéas. Numéro : la pastille du Sénat quand
la page en a (bloc à part, juste avant le texte), sinon le rang dans l'article. Un article
présent deux fois (exposé des motifs puis dispositif) : le dernier est gardé. Le test
`amendements_relies_a_leur_alinea` (avertissement) suit la part des amendements reliés.

Scrutins (`int_scrutin_amendements`) : seul un vote public a un scrutin (un vote à main levée
n'en a pas) et les commissions ne publient aucun vote nominatif. Dosleg `date_seance.lecidt`
porte l'identifiant du passage (`lecass.lecassidt`), pas celui de la lecture. À l'AN, rien ne
relie un scrutin à un amendement : les numéros sont lus dans l'objet (« l'amendement n° 5 de
Mme X à l'article 2… », jusqu'à la préposition qui introduit la cible, pour écarter le n° de
l'amendement sous-amendé) ; un candidat n'est gardé que s'il est seul à avoir le meilleur
indice (même dossier, sinon sort daté du jour du scrutin). Les « amendements identiques
suivants » ne sont pas numérotés : non reliés. Le test `scrutins_amendements_relies`
(avertissement) suit la part des scrutins sur amendement reliés.

`dossier.statut` : `promulgué` dès qu'une loi est trouvée, sinon l'état Dosleg (adopté, rejeté,
caduc, retiré, fusionné, en cours), sinon `inconnu` (dossier AN seul). Le test
`lois_promulguees_reliees_au_jo` (avertissement) signale si moins de 90 % des dossiers
promulgués depuis 1990 sont reliés à un texte du JO.

En CI, [`app/dbt/ci/raw_fixture.sql`](app/dbt/ci/raw_fixture.sql) crée des tables `raw_*`
minimales (la loi n° 2025-732 de bout en bout, plus un dossier Sénat seul et un AN seul).

Relancer dbt dans le cluster sans attendre 9 h 30 :

- **automatique** : le CronJob `legidata-dbt-modeles` (toutes les 10 min à :05, :15…, hors
  des minutes du CronJob fuel-watch qui le préemptait ; `legidata dbt --si-modifie`) compare l'empreinte du projet dbt de l'image à celle du dernier passage
  terminé (`meta.dbt_run`) et lance `dbt build` si elle diffère. Un merge qui change
  `app/dbt/` relance donc dbt au plus 10 min après le déploiement (build complet : ~6 min),
  sans que la CI l'attende. La nouvelle API attend ce build (initContainer `legidata
  dbt-attendre`, cf. [`api.yaml`](../api/api.yaml)) : d'ici là, l'ancien pod sert le site. Un build raté n'est pas
  rejoué avant 9 h 30 (ou un nouveau déploiement) ;
- **à la main** (kubeconfig admin, ou le connecteur kube sur demande) :

```bash
kubectl -n legidata create job --from=cronjob/legidata-dbt dbt-manuel
kubectl -n legidata logs -f job/dbt-manuel
```

## Nettoyage des Jobs

Chaque CronJob porte `ttlSecondsAfterFinished: 259200` (3 jours) dans son `jobTemplate` : un Job
terminé est supprimé avec ses pods 3 jours après la fin, **y compris les Jobs lancés à la main**
(`kubectl create job --from=cronjob/…` recopie le `jobTemplate`). Les `*JobsHistoryLimit`
ne purgent que les Jobs créés par le CronJob lui-même, pas les « manuel ». L'alerte
`LegidataArchiveStale` lit `kube_cronjob_status_last_successful_time`, elle ne dépend donc pas
des Jobs conservés.

Les Jobs créés **avant** ce réglage n'ont pas de TTL. On les purge une fois (kubeconfig admin) :

```bash
kubectl -n legidata get jobs                                     # repérer les *-manuel*, *-essai*
kubectl -n legidata delete job <nom>…                            # ceux qui sont terminés
kubectl -n legidata get pods --field-selector=status.phase!=Running   # pods ad hoc (explore-*…) à supprimer aussi
```

## Développer

Depuis la racine du repo (cf. [`README.md`](../../../README.md)) :

```bash
uv run legidata sources
uv run legidata db-init
psql "$LEGIDATA_DATABASE_URL" -f kube/systems/pipeline/app/dbt/ci/raw_fixture.sql   # base vide
uv run dbt build --project-dir kube/systems/pipeline/app/dbt --profiles-dir kube/systems/pipeline/app/dbt
docker build -f kube/systems/pipeline/app/Dockerfile -t legidata-pipeline .
```
