from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration par variables d'environnement (préfixe LEGIDATA_MCP_)."""

    model_config = SettingsConfigDict(env_prefix="LEGIDATA_MCP_", env_file=".env", extra="ignore")

    # API legidata (Service du ns) : le serveur MCP ne lit jamais la base lui-même.
    api_url: str = "http://legidata-api"
    # Délai par appel à l'API (une fiche d'amendement lit plusieurs tables).
    api_timeout: float = 20.0
    host: str = "0.0.0.0"
    port: int = 8000
