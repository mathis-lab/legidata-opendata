from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration par variables d'environnement (préfixe LEGIDATA_)."""

    model_config = SettingsConfigDict(env_prefix="LEGIDATA_", env_file=".env", extra="ignore")

    # Vide = libpq lit PGHOST, PGUSER, PGPASSWORD… En cluster : rôle legidata_api,
    # lecture seule sur marts (cf. kube/systems/api/api.yaml).
    database_url: str = ""


def get_settings() -> Settings:
    return Settings()
