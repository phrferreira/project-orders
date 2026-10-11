from project_orders.modules.project_requests.application.services.project_request_email_template import (  # noqa: E501
    build_new_project_request_email,
)
from tests.fakes import make_project_request_output


def test_email_contains_all_project_request_data():
    project_request = make_project_request_output()

    message = build_new_project_request_email(project_request, to="dev@example.com")

    assert message.to == "dev@example.com"
    assert message.subject == "Novo pedido de projeto: Landing Page"
    assert message.reply_to == "joao@example.com"
    for expected in ("João Silva", "joao@example.com", "84999999999", "30 dias", "R$ 1.000"):
        assert expected in message.text
        assert expected in message.html
    assert str(project_request.id) in message.text


def test_email_idempotency_key_is_derived_from_request_id():
    project_request = make_project_request_output()

    message = build_new_project_request_email(project_request, to="dev@example.com")

    assert message.idempotency_key == f"project-request-{project_request.id}"


def test_email_html_escapes_client_content():
    project_request = make_project_request_output(
        client_name="<script>alert(1)</script>",
        description="linha 1\n<img src=x onerror=alert(1)>",
    )

    message = build_new_project_request_email(project_request, to="dev@example.com")

    assert "<script>" not in message.html
    assert "<img" not in message.html
    assert "&lt;script&gt;" in message.html
    assert "linha 1<br>" in message.html


def test_email_subject_never_contains_client_input():
    project_request = make_project_request_output(client_name="Evil\r\nBcc: x@evil.com")

    message = build_new_project_request_email(project_request, to="dev@example.com")

    assert "Evil" not in message.subject
    assert "\n" not in message.subject
    assert "\r" not in message.subject
