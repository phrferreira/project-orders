import logging

import pytest

from project_orders.modules.project_requests.application.use_cases.notify_project_request_created import (  # noqa: E501
    NotifyProjectRequestCreatedUseCase,
)
from tests.fakes import FakeEmailService, make_project_request_output


@pytest.mark.asyncio
async def test_sends_email_to_configured_recipient():
    email_service = FakeEmailService()
    use_case = NotifyProjectRequestCreatedUseCase(email_service, "dev@example.com")

    delivered = await use_case.execute(make_project_request_output())

    assert delivered is True
    assert len(email_service.sent) == 1
    assert email_service.sent[0].to == "dev@example.com"


@pytest.mark.asyncio
async def test_provider_failure_is_swallowed_and_logged(caplog):
    email_service = FakeEmailService(fail=True)
    use_case = NotifyProjectRequestCreatedUseCase(email_service, "dev@example.com")

    with caplog.at_level(logging.ERROR, logger="project_orders.notifications"):
        delivered = await use_case.execute(make_project_request_output())

    assert delivered is False
    assert "Falha ao enviar notificação" in caplog.text


@pytest.mark.asyncio
async def test_failure_log_does_not_contain_client_data(caplog):
    email_service = FakeEmailService(fail=True)
    use_case = NotifyProjectRequestCreatedUseCase(email_service, "dev@example.com")

    with caplog.at_level(logging.ERROR, logger="project_orders.notifications"):
        await use_case.execute(make_project_request_output())

    assert "joao@example.com" not in caplog.text
    assert "84999999999" not in caplog.text


@pytest.mark.asyncio
async def test_skips_sending_when_recipient_is_not_configured():
    email_service = FakeEmailService()
    use_case = NotifyProjectRequestCreatedUseCase(email_service, None)

    delivered = await use_case.execute(make_project_request_output())

    assert delivered is False
    assert email_service.sent == []
