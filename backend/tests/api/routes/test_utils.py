from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings


def test_administrator_can_send_a_test_email(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    with (
        patch("app.core.config.settings.SMTP_HOST", "smtp.example.com"),
        patch("app.core.config.settings.EMAILS_FROM_EMAIL", "info@example.com"),
        patch("emails.message.Message.send") as send,
    ):
        r = client.post(
            f"{settings.API_V1_STR}/utils/test-email/",
            headers=administrator_token_headers,
            params={"email_to": "someone@example.com"},
        )

    assert r.status_code == 201
    send.assert_called_once()
    assert send.call_args.kwargs["to"] == "someone@example.com"
    assert send.call_args.kwargs["smtp"]["host"] == "smtp.example.com"
