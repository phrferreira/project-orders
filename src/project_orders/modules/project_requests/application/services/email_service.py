from dataclasses import dataclass
from typing import Protocol


class EmailDeliveryError(Exception):
    """Falha ao entregar um e-mail ao provedor.

    A mensagem nunca deve conter segredos (API key) nem dados do cliente.
    """


@dataclass(frozen=True)
class EmailMessage:
    """Mensagem de e-mail independente de provedor."""

    to: str
    subject: str
    text: str
    html: str
    reply_to: str | None = None
    # Evita envio duplicado caso o provedor receba a mesma requisição duas vezes.
    idempotency_key: str | None = None


class EmailService(Protocol):
    """Porta (interface) de envio de e-mail.

    A camada de aplicação depende apenas deste Protocol. Resend, SMTP ou
    qualquer outro provedor vivem na infraestrutura e podem ser trocados
    sem alterar as regras de negócio (Dependency Inversion).
    """

    async def send(self, message: EmailMessage) -> None:
        """Envia a mensagem ou levanta EmailDeliveryError."""
        ...
