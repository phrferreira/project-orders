import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from project_orders.core.config import Settings, get_settings
from project_orders.core.security.middleware import (
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from project_orders.core.security.rate_limiter import InMemoryRateLimiter
from project_orders.modules.project_requests.presentation.routes.project_requests import (
    router as project_requests_router,
)

logger = logging.getLogger("project_orders")


def create_app() -> FastAPI:
    """Application factory.

    Usar uma factory (em vez de uma instância global de módulo)
    facilita testes, permite configuração diferente por ambiente
    e evita import side-effects indesejados.
    """
    settings = get_settings()
    configure_logging(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        # Em produção, esconder docs interativos reduz superfície de
        # reconhecimento por atacantes automatizados.
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
    )

    app.state.rate_limiter = InMemoryRateLimiter(
        max_requests=settings.rate_limit_max_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )

    register_middlewares(app, settings)
    register_exception_handlers(app)
    register_routes(app)

    return app


def configure_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def register_middlewares(app: FastAPI, settings: Settings) -> None:
    # No Starlette, o ÚLTIMO middleware adicionado é o mais externo. Ordem final
    # de execução: CORS -> cabeçalhos de segurança -> limite de corpo -> rota
    # (rate limit -> validação). CORS fica por fora para que até as respostas de
    # erro (413/429) carreguem os cabeçalhos CORS e o navegador consiga lê-las.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware, enable_hsts=settings.is_production)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        max_age=600,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Devolve só o campo e a mensagem. Os erros brutos do Pydantic incluem o
        # valor enviado ("input"), o que ecoaria dados do cliente de volta.
        errors = [
            {
                "field": ".".join(str(part) for part in error["loc"][1:]),
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        logger.info(
            "Validation failed on %s %s (%d errors)", request.method, request.url.path, len(errors)
        )
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid project request.", "errors": errors},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Nunca expor stack trace, mensagens internas ou detalhes de
        # infraestrutura ao cliente. O detalhe completo vai só para o log.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error."},
        )


def register_routes(app: FastAPI) -> None:
    settings = get_settings()

    @app.api_route("/health", methods=["GET", "HEAD"], tags=["health"])
    async def health_check() -> dict[str, str]:
        return {
            "status": "ok",
            "environment": settings.environment,
        }

    app.include_router(project_requests_router)


app = create_app()
