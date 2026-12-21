from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration par variables d'environnement (préfixe LEGIDATA_)."""

    model_config = SettingsConfigDict(env_prefix="LEGIDATA_", env_file=".env", extra="ignore")

    # libpq / psycopg. En cluster : l'URI du Secret <cluster>-app généré par CloudNativePG.
    database_url: str = "postgresql://legidata:legidata@localhost:5432/legidata"
    # Archive brute : chaque fichier téléchargé y est gardé (les deltas DILA expirent).
    archive_dir: Path = Path("archive")


def get_settings() -> Settings:
    return Settings()
