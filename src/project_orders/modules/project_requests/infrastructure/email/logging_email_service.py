import logging

from project_orders.modules.project_requests.application.services.email_service import (
    EmailMessage,
)

logger = logging.getLogger("project_orders.email")


class LoggingEmailService:
    """EmailService para desenvolvimento: não envia nada, só registra em log.

    Usado quando as credenciais do provedor não estão configuradas, assim a
    API continua funcionando localmente sem depender de um serviço externo.
    O conteúdo do e-mail não é logado (contém dados pessoais do cliente).
    """

    async def send(self, message: EmailMessage) -> None:
        logger.info(
            "E-mail não enviado (provedor não configurado). Assunto: %s",
            message.subject,
        )
