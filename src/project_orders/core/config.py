import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações centralizadas da aplicação.

    Todos os valores sensíveis vêm de variáveis de ambiente / .env,
    nunca hardcoded no código-fonte.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Project Orders"
    app_version: str = "0.1.0"
    environment: Literal["development", "production", "test"] = "development"

    # Preenchido a partir da Fase 2 (persistência)
    database_url: str | None = None

    # Preenchido a partir da Fase 3 (e-mail)
    email_api_key: str | None = None
    email_from: str | None = None
    email_to: str | None = None
    email_timeout_seconds: float = 10.0

    # Fase 4 (segurança)
    # Aceita lista separada por vírgula ou JSON. NoDecode evita que o
    # pydantic-settings tente decodificar JSON antes do validator abaixo.
    cors_origins: Annotated[list[str], NoDecode] = []

    # Limite de tamanho do corpo da requisição (bytes).
    max_request_body_bytes: int = 64 * 1024

    # Rate limit do endpoint público (janela deslizante, por IP).
    rate_limit_enabled: bool = True
    rate_limit_max_requests: int = 5
    rate_limit_window_seconds: int = 60

    # Só ative atrás de um proxy reverso confiável (Nginx, Fase 7/8):
    # caso contrário o cliente poderia forjar X-Forwarded-For.
    trust_proxy_headers: bool = False

    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []
            if value.startswith("["):
                return json.loads(value)
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _validate_production(self) -> "Settings":
        if not self.is_production:
            return self
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS não pode conter '*' em produção.")
        if not self.cors_origins:
            raise ValueError("Defina CORS_ORIGINS em produção (origens do frontend autorizado).")
        if not self.database_url:
            raise ValueError("DATABASE_URL é obrigatória em produção.")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Retorna a instância única (cacheada) de Settings.

    Usar via Depends(get_settings) no FastAPI garante que a
    configuração seja carregada uma única vez e possa ser
    facilmente substituída em testes (dependency override).
    """
    return Settings()
