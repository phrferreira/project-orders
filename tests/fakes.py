import uuid
from datetime import UTC, datetime
from typing import Any

from project_orders.modules.project_requests.application.dtos.project_request_output import (
    ProjectRequestOutput,
)
from project_orders.modules.project_requests.application.services.email_service import (
    EmailDeliveryError,
    EmailMessage,
)
from project_orders.modules.project_requests.domain.enums.project_request_status import (
    ProjectRequestStatus,
)
from project_orders.modules.project_requests.domain.enums.project_type import ProjectType


class FakeEmailService:
    """EmailService de teste: guarda as mensagens em memória (ou falha de propósito)."""

    def __init__(self, *, fail: bool = False) -> None:
        self.sent: list[EmailMessage] = []
        self.fail = fail

    async def send(self, message: EmailMessage) -> None:
        if self.fail:
            raise EmailDeliveryError("falha simulada")
        self.sent.append(message)


def make_project_request_output(**overrides: Any) -> ProjectRequestOutput:
    data: dict[str, Any] = {
        "id": uuid.uuid4(),
        "client_name": "João Silva",
        "client_email": "joao@example.com",
        "whatsapp": "84999999999",
        "project_type": ProjectType.LANDING_PAGE,
        "description": "Preciso de uma landing page para apresentar minha empresa.",
        "deadline": "30 dias",
        "budget": "R$ 1.000 - R$ 2.000",
        "status": ProjectRequestStatus.PENDING,
        "created_at": datetime.now(UTC),
    }
    data.update(overrides)
    return ProjectRequestOutput(**data)
