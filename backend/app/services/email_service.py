import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger(__name__)


def is_mailpit_mode() -> bool:
    """Return True when emails are routed to the local Mailpit dev catcher."""
    return (
        settings.SMTP_HOST.strip().lower() in {"mailpit", "localhost", "127.0.0.1"}
        and settings.SMTP_PORT == 1025
    )


def _resolve_from_address() -> str:
    """Use SMTP_FROM, or align with SMTP_USER automatically when real SMTP is active."""
    configured = settings.SMTP_FROM.strip()
    if (
        settings.SMTP_USER.strip()
        and (not configured or configured.endswith("studentmarket.local>"))
    ):
        return f"Student Market <{settings.SMTP_USER.strip()}>"
    return configured or "Student Market <noreply@studentmarket.local>"


def _deliver_email(msg: EmailMessage, recipient_email: str, label: str) -> None:
    host = settings.SMTP_HOST
    port = settings.SMTP_PORT
    use_ssl = port == 465
    use_starttls = settings.SMTP_TLS and not use_ssl

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                if use_starttls:
                    server.starttls()
                    server.ehlo()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        logger.info("Sent %s email to %s via %s:%s", label, recipient_email, host, port)
    except Exception as exc:
        logger.exception("Failed to send %s email to %s: %s", label, recipient_email, exc)
        raise RuntimeError(
            "Unable to deliver the email right now. Please check SMTP configuration and try again."
        ) from exc


def send_verification_code_email(
    recipient_email: str,
    full_name: str,
    code: str,
    expires_minutes: int | None = None,
) -> None:
    """Send a 6-digit registration verification code via configured SMTP (Mailpit or live SMTP)."""
    ttl = expires_minutes or settings.EMAIL_OTP_EXPIRE_MINUTES
    display_name = full_name.strip() or "Student"

    msg = EmailMessage()
    msg["Subject"] = f"{code} is your Student Market verification code"
    msg["From"] = _resolve_from_address()
    msg["To"] = recipient_email

    plain_body = (
        f"Hi {display_name},\n\n"
        f"Welcome to Student Market! Enter this 6-digit verification code to verify your "
        f"university email address and create your account:\n\n"
        f"    {code}\n\n"
        f"This code expires in {ttl} minutes.\n"
        f"If you did not request this code, you can safely ignore this email.\n\n"
        f"— Student Market Team"
    )

    html_body = f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:24px;background-color:#f9fafb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#111827;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:16px;border:1px solid #e5e7eb;overflow:hidden;">
      <div style="background:#2563eb;padding:20px 24px;color:#ffffff;">
        <div style="font-size:18px;font-weight:700;letter-spacing:-0.01em;">Student Market</div>
        <div style="font-size:13px;color:#dbeafe;margin-top:4px;">University Email Verification</div>
      </div>
      <div style="padding:28px 24px;">
        <p style="margin:0 0 12px;font-size:15px;">Hi <strong>{display_name}</strong>,</p>
        <p style="margin:0 0 20px;font-size:14px;line-height:1.5;color:#4b5563;">
          Use the 6-digit approval code below to confirm your student email address and finish creating your Student Market account:
        </p>
        <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:12px;padding:18px;text-align:center;margin-bottom:20px;">
          <span style="font-size:32px;font-weight:800;letter-spacing:0.3em;color:#1d4ed8;font-family:monospace;">{code}</span>
        </div>
        <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
          This code is valid for <strong>{ttl} minutes</strong> and can only be used once.
        </p>
        <p style="margin:0;font-size:12px;color:#9ca3af;">
          If you did not request an account on Student Market, you can ignore this message.
        </p>
      </div>
    </div>
  </body>
</html>
"""

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")
    _deliver_email(msg, recipient_email, "registration OTP")


def send_password_reset_code_email(
    recipient_email: str,
    full_name: str,
    code: str,
    expires_minutes: int | None = None,
) -> None:
    """Send a 6-digit password reset code via configured SMTP (Mailpit or live SMTP)."""
    ttl = expires_minutes or settings.EMAIL_OTP_EXPIRE_MINUTES
    display_name = full_name.strip() or "Student"

    msg = EmailMessage()
    msg["Subject"] = f"{code} is your Student Market password reset code"
    msg["From"] = _resolve_from_address()
    msg["To"] = recipient_email

    plain_body = (
        f"Hi {display_name},\n\n"
        f"We received a request to reset the password for your Student Market account.\n"
        f"Enter this 6-digit reset code on the password reset page:\n\n"
        f"    {code}\n\n"
        f"This code expires in {ttl} minutes and can only be used once.\n"
        f"If you did not request a password reset, you can safely ignore this email — your password will remain unchanged.\n\n"
        f"— Student Market Team"
    )

    html_body = f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:24px;background-color:#f9fafb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#111827;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:16px;border:1px solid #e5e7eb;overflow:hidden;">
      <div style="background:#2563eb;padding:20px 24px;color:#ffffff;">
        <div style="font-size:18px;font-weight:700;letter-spacing:-0.01em;">Student Market</div>
        <div style="font-size:13px;color:#dbeafe;margin-top:4px;">Password Reset Request</div>
      </div>
      <div style="padding:28px 24px;">
        <p style="margin:0 0 12px;font-size:15px;">Hi <strong>{display_name}</strong>,</p>
        <p style="margin:0 0 20px;font-size:14px;line-height:1.5;color:#4b5563;">
          Enter the 6-digit reset code below to choose a new password for your Student Market account:
        </p>
        <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:12px;padding:18px;text-align:center;margin-bottom:20px;">
          <span style="font-size:32px;font-weight:800;letter-spacing:0.3em;color:#1d4ed8;font-family:monospace;">{code}</span>
        </div>
        <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
          This code is valid for <strong>{ttl} minutes</strong> and can only be used once.
        </p>
        <p style="margin:0;font-size:12px;color:#9ca3af;">
          If you did not request a password reset, you can safely ignore this email.
        </p>
      </div>
    </div>
  </body>
</html>
"""

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")
    _deliver_email(msg, recipient_email, "password reset OTP")
