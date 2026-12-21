-- Schémas : une source = son schéma brut ; dbt écrit staging / intermediate / marts.
CREATE SCHEMA IF NOT EXISTS raw_an;
CREATE SCHEMA IF NOT EXISTS raw_senat;
CREATE SCHEMA IF NOT EXISTS raw_dila;
CREATE SCHEMA IF NOT EXISTS raw_textes;
CREATE SCHEMA IF NOT EXISTS meta;
CREATE SCHEMA IF NOT EXISTS marts;

-- Journal des chargements : reprise incrémentale et alertes (« aucun delta depuis N jours »).
CREATE TABLE IF NOT EXISTS meta.import_run (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source      text        NOT NULL,
    mode        text        NOT NULL CHECK (mode IN ('full', 'incremental')),
    archive     text,
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status      text        NOT NULL DEFAULT 'running'
                            CHECK (status IN ('running', 'succeeded', 'failed')),
    rows_loaded bigint,
    error       text
);

CREATE INDEX IF NOT EXISTS import_run_source_started_idx
    ON meta.import_run (source, started_at DESC);

-- Rôle de l'API (créé par CloudNativePG, managed.roles) : lecture seule sur marts.
-- Les droits par défaut couvrent les tables et vues que dbt (re)crée ensuite.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'legidata_api') THEN
        GRANT USAGE ON SCHEMA marts TO legidata_api;
        GRANT SELECT ON ALL TABLES IN SCHEMA marts TO legidata_api;
        ALTER DEFAULT PRIVILEGES IN SCHEMA marts GRANT SELECT ON TABLES TO legidata_api;
    END IF;
END
$$;

-- Passages de `legidata dbt` : empreinte du projet dbt construit (relance quand un déploiement
-- change les modèles, cf. CronJob legidata-dbt-modeles).
CREATE TABLE IF NOT EXISTS meta.dbt_run (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    empreinte   text        NOT NULL,
    declencheur text        NOT NULL CHECK (declencheur IN ('quotidien', 'modeles')),
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status      text        NOT NULL DEFAULT 'running'
                            CHECK (status IN ('running', 'succeeded', 'failed'))
);

-- L'initContainer de l'API lit meta.dbt_run avec son rôle pour attendre que les marts soient
-- construits avec les modèles de son commit.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'legidata_api') THEN
        GRANT USAGE ON SCHEMA meta TO legidata_api;
        GRANT SELECT ON meta.dbt_run TO legidata_api;
    END IF;
END
$$;
