import httpx

from project_orders.modules.project_requests.application.services.email_service import (
    EmailDeliveryError,
    EmailMessage,
)

RESEND_API_URL = "https://api.resend.com/emails"


class ResendEmailService:
    """Implementação de EmailService usando a API HTTP do Resend.

    A API key vive só no backend (variável de ambiente) e nunca aparece em
    logs nem em mensagens de erro.
    """

    def __init__(
        self,
        *,
        api_key: str,
        sender: str,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._sender = sender
        self._timeout = timeout_seconds
        # `transport` existe para permitir testes sem rede (httpx.MockTransport).
        self._transport = transport

    async def send(self, message: EmailMessage) -> None:
        payload: dict[str, object] = {
            "from": self._sender,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
        }
        if message.reply_to:
            payload["reply_to"] = message.reply_to

        headers = {"Authorization": f"Bearer {self._api_key}"}
        if message.idempotency_key:
            headers["Idempotency-Key"] = message.idempotency_key

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.post(RESEND_API_URL, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            # Só o tipo da exceção: a mensagem original pode conter detalhes internos.
            raise EmailDeliveryError(
                f"Falha de comunicação com o Resend ({type(exc).__name__})."
            ) from None

        if response.status_code >= 400:
            # Não incluímos o corpo da resposta: pode refletir dados enviados.
            raise EmailDeliveryError(f"Resend recusou o envio (HTTP {response.status_code}).")
