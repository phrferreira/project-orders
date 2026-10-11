import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from project_orders.core.config import Settings, get_settings
from project_orders.core.database import Base, get_db_session
from project_orders.main import create_app
from project_orders.modules.project_requests.presentation.dependencies import get_email_service
from tests.fakes import FakeEmailService


@pytest.fixture
async def db_session():
    """Cria um banco de teste isolado para cada teste."""

    settings = get_settings()

    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL não configurada. Defina-a no .env antes de executar os testes."
        )

    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
    )

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        async with session_factory() as session:
            yield session

        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)

    finally:
        await engine.dispose()


@pytest.fixture
def email_service() -> FakeEmailService:
    """Fake de e-mail: garante que nenhum teste envie e-mail de verdade."""
    return FakeEmailService()


@pytest.fixture
async def client(db_session, email_service):
    app = create_app()

    async def override_get_db_session():
        yield db_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_email_service] = lambda: email_service
    # Destinatário fixo nos testes, independente do .env de quem roda.
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        environment="test",
        email_to="dev@example.com",
    )

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as async_client:
        yield async_client

    app.dependency_overrides.clear()
