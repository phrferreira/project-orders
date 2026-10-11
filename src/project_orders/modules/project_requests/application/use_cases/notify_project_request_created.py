import logging

from project_orders.modules.project_requests.application.dtos.project_request_output import (
    ProjectRequestOutput,
)
from project_orders.modules.project_requests.application.services.email_service import (
    EmailService,
)
from project_orders.modules.project_requests.application.services.project_request_email_template import (  # noqa: E501
    build_new_project_request_email,
)

logger = logging.getLogger("project_orders.notifications")


class NotifyProjectRequestCreatedUseCase:
    """Caso de uso: avisa o desenvolvedor que um novo pedido foi criado.

    Só deve ser executado DEPOIS de a solicitação estar persistida. Se o
    provedor de e-mail falhar, o erro é registrado em log e engolido: o
    pedido já está salvo e não pode ser perdido nem devolvido como erro
    ao cliente por causa de um problema de notificação.
    """

    def __init__(self, email_service: EmailService, notification_recipient: str | None) -> None:
        self._email_service = email_service
        self._notification_recipient = notification_recipient

    async def execute(self, project_request: ProjectRequestOutput) -> bool:
        """Retorna True se o e-mail foi entregue ao provedor, False caso contrário."""
        if not self._notification_recipient:
            logger.warning(
                "EMAIL_TO não configurado; notificação do pedido %s não enviada.",
                project_request.id,
            )
            return False

        message = build_new_project_request_email(
            project_request,
            to=self._notification_recipient,
        )

        try:
            await self._email_service.send(message)
        except Exception:
            # Logamos só o id: nada de dados do cliente nem de segredos nos logs.
            logger.exception(
                "Falha ao enviar notificação do pedido %s.",
                project_request.id,
            )
            return False

        return True
