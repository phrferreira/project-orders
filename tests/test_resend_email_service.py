import json

import httpx
import pytest

from project_orders.modules.project_requests.application.services.email_service import (
    EmailDeliveryError,
    EmailMessage,
)
from project_orders.modules.project_requests.infrastructure.email.resend_email_service import (
    RESEND_API_URL,
    ResendEmailService,
)

MESSAGE = EmailMessage(
    to="dev@example.com",
    subject="Novo pedido de projeto: Landing Page",
    text="texto",
    html="<p>html</p>",
    reply_to="joao@example.com",
    idempotency_key="project-request-123",
)


def make_service(handler) -> ResendEmailService:
    return ResendEmailService(
        api_key="re_test_key",
        sender="Project Orders <onboarding@resend.dev>",
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.asyncio
async def test_sends_expected_request_to_resend():
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"id": "abc"})

    await make_service(handler).send(MESSAGE)

    request = captured["request"]
    assert str(request.url) == RESEND_API_URL
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer re_test_key"
    assert request.headers["Idempotency-Key"] == "project-request-123"
    body = json.loads(request.content)
    assert body["from"] == "Project Orders <onboarding@resend.dev>"
    assert body["to"] == ["dev@example.com"]
    assert body["subject"] == MESSAGE.subject
    assert body["reply_to"] == "joao@example.com"
    assert body["html"] == "<p>html</p>"


@pytest.mark.asyncio
async def test_http_error_raises_delivery_error_without_leaking_secrets():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "invalid key re_test_key"})

    with pytest.raises(EmailDeliveryError) as exc_info:
        await make_service(handler).send(MESSAGE)

    assert "401" in str(exc_info.value)
    assert "re_test_key" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_network_error_raises_delivery_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom re_test_key")

    with pytest.raises(EmailDeliveryError) as exc_info:
        await make_service(handler).send(MESSAGE)

    assert "re_test_key" not in str(exc_info.value)
