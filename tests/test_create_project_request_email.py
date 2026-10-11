import pytest

from tests.test_create_project_request import VALID_PAYLOAD


@pytest.mark.asyncio
async def test_creating_a_request_sends_notification_email(client, email_service):
    response = await client.post("/api/v1/project-requests", json=VALID_PAYLOAD)

    assert response.status_code == 201
    assert len(email_service.sent) == 1
    message = email_service.sent[0]
    assert message.to == "dev@example.com"
    assert message.reply_to == VALID_PAYLOAD["client_email"]
    assert response.json()["id"] in message.text


@pytest.mark.asyncio
async def test_invalid_request_does_not_send_email(client, email_service):
    payload = {**VALID_PAYLOAD, "client_email": "email-invalido"}

    response = await client.post("/api/v1/project-requests", json=payload)

    assert response.status_code == 422
    assert email_service.sent == []


@pytest.mark.asyncio
async def test_email_failure_does_not_fail_the_request(client, email_service):
    email_service.fail = True

    response = await client.post("/api/v1/project-requests", json=VALID_PAYLOAD)

    assert response.status_code == 201
    assert response.json()["status"] == "PENDING"
    assert email_service.sent == []
