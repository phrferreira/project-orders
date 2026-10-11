import pytest
from httpx import ASGITransport, AsyncClient

from project_orders.core.config import Settings, get_settings
from project_orders.core.database import get_db_session
from project_orders.core.security.rate_limiter import InMemoryRateLimiter
from project_orders.main import create_app
from project_orders.modules.project_requests.presentation.dependencies import get_email_service
from tests.test_create_project_request import VALID_PAYLOAD

URL = "/api/v1/project-requests"
ALLOWED_ORIGIN = "http://localhost:5173"


@pytest.fixture
def make_client(monkeypatch, db_session, email_service):
    """Cria um client com Settings customizadas (cada chamada = app novo)."""
    clients: list[AsyncClient] = []

    def factory(**overrides) -> AsyncClient:
        settings = Settings(
            _env_file=None,
            environment="test",
            email_to="dev@example.com",
            **overrides,
        )
        monkeypatch.setattr("project_orders.main.get_settings", lambda: settings)
        app = create_app()

        async def override_session():
            yield db_session

        app.dependency_overrides[get_db_session] = override_session
        app.dependency_overrides[get_email_service] = lambda: email_service
        app.dependency_overrides[get_settings] = lambda: settings
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        return client

    yield factory


# ---------- CORS ----------


async def test_cors_allows_configured_origin(make_client):
    client = make_client(cors_origins=[ALLOWED_ORIGIN])

    response = await client.options(
        URL,
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "access-control-allow-credentials" not in response.headers


async def test_cors_blocks_unknown_origin(make_client):
    client = make_client(cors_origins=[ALLOWED_ORIGIN])

    response = await client.options(
        URL,
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert "access-control-allow-origin" not in response.headers


async def test_cors_disabled_when_no_origins_configured(make_client):
    client = make_client()

    response = await client.get("/health", headers={"Origin": ALLOWED_ORIGIN})

    assert "access-control-allow-origin" not in response.headers


# ---------- Rate limit ----------


async def test_rate_limit_returns_429_after_limit(make_client):
    client = make_client(rate_limit_max_requests=2, rate_limit_window_seconds=60)

    first = await client.post(URL, json=VALID_PAYLOAD)
    second = await client.post(URL, json=VALID_PAYLOAD)
    third = await client.post(URL, json=VALID_PAYLOAD)

    assert first.status_code == 201
    assert second.status_code == 201
    assert third.status_code == 429
    assert int(third.headers["retry-after"]) >= 1
    assert third.json() == {"detail": "Too many requests. Try again later."}


async def test_rate_limit_runs_before_validation(make_client):
    client = make_client(rate_limit_max_requests=1)

    await client.post(URL, json=VALID_PAYLOAD)
    response = await client.post(URL, json={"lixo": True})

    assert response.status_code == 429


async def test_rate_limit_can_be_disabled(make_client):
    client = make_client(rate_limit_enabled=False, rate_limit_max_requests=1)

    statuses = [(await client.post(URL, json=VALID_PAYLOAD)).status_code for _ in range(3)]

    assert statuses == [201, 201, 201]


async def test_rate_limit_ignores_forwarded_for_by_default(make_client):
    client = make_client(rate_limit_max_requests=1)

    await client.post(URL, json=VALID_PAYLOAD, headers={"X-Forwarded-For": "1.1.1.1"})
    response = await client.post(URL, json=VALID_PAYLOAD, headers={"X-Forwarded-For": "2.2.2.2"})

    assert response.status_code == 429


async def test_rate_limit_uses_last_forwarded_for_when_proxy_trusted(make_client):
    client = make_client(rate_limit_max_requests=1, trust_proxy_headers=True)

    # O cliente forja o primeiro valor; o proxy acrescenta o IP real ao final.
    await client.post(URL, json=VALID_PAYLOAD, headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.1"})
    same_real_ip = await client.post(
        URL, json=VALID_PAYLOAD, headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.1"}
    )
    other_real_ip = await client.post(
        URL, json=VALID_PAYLOAD, headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.2"}
    )

    assert same_real_ip.status_code == 429
    assert other_real_ip.status_code == 201


def test_sliding_window_releases_after_window():
    now = 0.0
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=10, clock=lambda: now)

    assert limiter.check("ip") == 0
    assert limiter.check("ip") == 0
    assert limiter.check("ip") == 10
    assert limiter.check("outro-ip") == 0

    now = 10.0
    assert limiter.check("ip") == 0


# ---------- Limite de payload ----------


async def test_oversized_payload_is_rejected_with_413(make_client):
    client = make_client(max_request_body_bytes=1024)
    payload = {**VALID_PAYLOAD, "description": "x" * 2000}

    response = await client.post(URL, json=payload)

    assert response.status_code == 413
    assert response.json() == {"detail": "Payload too large."}


async def test_oversized_streamed_payload_is_rejected_without_content_length(make_client):
    client = make_client(max_request_body_bytes=1024)

    async def body():
        for _ in range(4):
            yield b"x" * 512

    response = await client.post(URL, content=body(), headers={"Content-Type": "application/json"})

    assert response.status_code == 413


# ---------- Cabeçalhos de segurança ----------


async def test_security_headers_are_present(make_client):
    client = make_client()

    response = await client.get("/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers


async def test_security_headers_present_on_error_responses(make_client):
    client = make_client(rate_limit_max_requests=1)

    await client.post(URL, json=VALID_PAYLOAD)
    response = await client.post(URL, json=VALID_PAYLOAD)

    assert response.status_code == 429
    assert response.headers["x-content-type-options"] == "nosniff"


# ---------- Erros sem vazamento ----------


async def test_validation_error_does_not_echo_input(make_client):
    client = make_client()
    secret = "valor-que-nao-deve-voltar"
    payload = {**VALID_PAYLOAD, "client_email": secret}

    response = await client.post(URL, json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "Invalid project request."
    assert body["errors"][0]["field"] == "client_email"
    assert secret not in response.text


async def test_unhandled_error_hides_internal_details(make_client):
    client = make_client()
    app = client._transport.app  # type: ignore[attr-defined]

    async def broken_session():
        raise RuntimeError("postgresql://user:senha@host/db")
        yield

    app.dependency_overrides[get_db_session] = broken_session
    client._transport = ASGITransport(app=app, raise_app_exceptions=False)

    response = await client.post(URL, json=VALID_PAYLOAD)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error."}
    assert "senha" not in response.text


# ---------- Honeypot ----------


async def test_honeypot_discards_request_silently(make_client, email_service):
    client = make_client()

    response = await client.post(URL, json={**VALID_PAYLOAD, "website": "http://spam.example"})

    assert response.status_code == 201
    assert response.json()["status"] == "PENDING"
    assert email_service.sent == []


async def test_empty_honeypot_is_processed_normally(make_client):
    client = make_client()

    response = await client.post(URL, json={**VALID_PAYLOAD, "website": ""})

    assert response.status_code == 201


# ---------- Configuração ----------


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            environment="production",
            cors_origins=["*"],
            database_url="postgresql+asyncpg://x",
        )


def test_production_requires_cors_origins_and_database():
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(_env_file=None, environment="production", database_url="postgresql+asyncpg://x")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(_env_file=None, environment="production", cors_origins=[ALLOWED_ORIGIN])


def test_cors_origins_accepts_comma_separated_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://meusite.com")

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:5173", "https://meusite.com"]


async def test_production_enables_hsts_and_hides_docs(monkeypatch):
    settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins=[ALLOWED_ORIGIN],
        database_url="postgresql+asyncpg://x",
    )
    monkeypatch.setattr("project_orders.main.get_settings", lambda: settings)
    app = create_app()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        health = await client.get("/health")
        docs = await client.get("/docs")

    assert "strict-transport-security" in health.headers
    assert docs.status_code == 404
