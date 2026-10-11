from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from project_orders.core.config import Settings, get_settings
from project_orders.core.database import get_db_session
from project_orders.modules.project_requests.application.dtos.project_request_input import (
    ProjectRequestInput,
)
from project_orders.modules.project_requests.application.dtos.project_request_output import (
    ProjectRequestOutput,
)
from project_orders.modules.project_requests.application.services.email_service import (
    EmailService,
)
from project_orders.modules.project_requests.application.use_cases.create_project_request import (
    CreateProjectRequestUseCase,
)
from project_orders.modules.project_requests.application.use_cases.notify_project_request_created import (  # noqa: E501
    NotifyProjectRequestCreatedUseCase,
)
from project_orders.modules.project_requests.infrastructure.repositories.sqlalchemy_project_request_repository import (
    SQLAlchemyProjectRequestRepository,
)
from project_orders.modules.project_requests.presentation.dependencies import get_email_service

router = APIRouter(prefix="/api/v1/project-requests", tags=["project-requests"])


@router.post(
    "",
    response_model=ProjectRequestOutput,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_request(
    payload: ProjectRequestInput,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    email_service: EmailService = Depends(get_email_service),
    settings: Settings = Depends(get_settings),
) -> ProjectRequestOutput:
    repository = SQLAlchemyProjectRequestRepository(session)
    use_case = CreateProjectRequestUseCase(repository)
    project_request = await use_case.execute(payload)

    # Ordem importante (seção 12 da especificação): primeiro persiste, depois
    # notifica. O e-mail roda em background, depois da resposta, para que a
    # latência do provedor não atrase o cliente e uma falha de e-mail nunca
    # derrube um pedido que já foi salvo.
    notifier = NotifyProjectRequestCreatedUseCase(email_service, settings.email_to)
    background_tasks.add_task(notifier.execute, project_request)

    return project_request
