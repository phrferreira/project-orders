import re
from html import escape

from project_orders.modules.project_requests.application.dtos.project_request_output import (
    ProjectRequestOutput,
)
from project_orders.modules.project_requests.application.services.email_service import (
    EmailMessage,
)
from project_orders.modules.project_requests.domain.enums.project_type import ProjectType

PROJECT_TYPE_LABELS: dict[ProjectType, str] = {
    ProjectType.LANDING_PAGE: "Landing Page",
    ProjectType.WEBSITE: "Website",
    ProjectType.WEB_SYSTEM: "Sistema Web",
    ProjectType.API_BACKEND: "API / Backend",
    ProjectType.FULL_STACK: "Full Stack",
    ProjectType.ECOMMERCE: "E-commerce",
    ProjectType.OTHER: "Outro",
}

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _clean(value: str) -> str:
    """Remove caracteres de controle (mantém \\n e \\t) de texto vindo do cliente."""
    return _CONTROL_CHARS.sub("", value)


def build_new_project_request_email(
    project_request: ProjectRequestOutput,
    *,
    to: str,
) -> EmailMessage:
    """Monta o e-mail de notificação de um novo pedido de projeto.

    Todo conteúdo informado pelo cliente é tratado como não confiável:
    no HTML ele é escapado (evita injeção de HTML no e-mail do desenvolvedor)
    e o assunto usa apenas valores controlados pelo backend.
    """
    project_type = PROJECT_TYPE_LABELS[project_request.project_type]

    name = _clean(project_request.client_name)
    email = _clean(str(project_request.client_email))
    whatsapp = _clean(project_request.whatsapp)
    deadline = _clean(project_request.deadline)
    budget = _clean(project_request.budget)
    description = _clean(project_request.description)

    subject = f"Novo pedido de projeto: {project_type}"

    text = "\n".join(
        [
            "Novo pedido de projeto",
            "",
            "Cliente:",
            name,
            "",
            "E-mail:",
            email,
            "",
            "WhatsApp:",
            whatsapp,
            "",
            "Tipo:",
            project_type,
            "",
            "Prazo:",
            deadline,
            "",
            "Orçamento:",
            budget,
            "",
            "Descrição:",
            description,
            "",
            f"ID: {project_request.id}",
        ]
    )

    def row(label: str, value: str) -> str:
        return (
            f'<tr><td style="padding:4px 12px 4px 0;color:#6b7aaa;vertical-align:top">'
            f"{escape(label)}</td>"
            f'<td style="padding:4px 0">{escape(value)}</td></tr>'
        )

    description_html = escape(description).replace("\n", "<br>")

    html = (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#151828;max-width:600px">'
        '<h2 style="margin:0 0 16px">Novo pedido de projeto</h2>'
        "<table>"
        f"{row('Cliente', name)}"
        f"{row('E-mail', email)}"
        f"{row('WhatsApp', whatsapp)}"
        f"{row('Tipo', project_type)}"
        f"{row('Prazo', deadline)}"
        f"{row('Orçamento', budget)}"
        "</table>"
        '<h3 style="margin:16px 0 8px">Descrição</h3>'
        f'<p style="margin:0">{description_html}</p>'
        f'<p style="margin-top:24px;color:#6b7aaa;font-size:12px">ID: {project_request.id}</p>'
        "</div>"
    )

    return EmailMessage(
        to=to,
        subject=subject,
        text=text,
        html=html,
        reply_to=email,
        idempotency_key=f"project-request-{project_request.id}",
    )
