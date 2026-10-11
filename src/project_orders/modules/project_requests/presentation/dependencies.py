import logging

from fastapi import Depends

from project_orders.core.config import Settings, get_settings
from project_orders.modules.project_requests.application.services.email_service import (
    EmailService,
)
from project_orders.modules.project_requests.infrastructure.email.logging_email_service import (
    LoggingEmailService,
)
from project_orders.modules.project_requests.infrastructure.email.resend_email_service import (
    ResendEmailService,
)

logger = logging.getLogger("project_orders")


def get_email_service(settings: Settings = Depends(get_settings)) -> EmailService:
    """Escolhe a implementação de EmailService conforme a configuração.

    Com EMAIL_API_KEY e EMAIL_FROM definidos usa o Resend; caso contrário
    cai no LoggingEmailService (útil em desenvolvimento). Nos testes esta
    dependência é substituída por um fake via dependency_overrides.
    """
    if settings.email_api_key and settings.email_from:
        return ResendEmailService(
            api_key=settings.email_api_key,
            sender=settings.email_from,
            timeout_seconds=settings.email_timeout_seconds,
        )

    if settings.is_production:
        logger.warning(
            "Provedor de e-mail não configurado em produção: "
            "defina EMAIL_API_KEY e EMAIL_FROM para receber as notificações."
        )

    return LoggingEmailService()
