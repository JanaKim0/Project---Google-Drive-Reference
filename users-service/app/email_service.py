import smtplib
from email.message import EmailMessage

from app.config import (
    FRONTEND_URL,
    MAGIC_LINK_EXPIRE_MINUTES,
    OTP_EXPIRE_MINUTES,
    PASSWORD_MAX_AGE_MINUTES,
    PASSWORD_RESET_EXPIRE_MINUTES,
    SMTP_FROM,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_TIMEOUT_SECONDS,
)


def _send_email(to_email: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = SMTP_FROM
    message["To"] = to_email
    message.set_content(body)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
        smtp.send_message(message)


def send_verification_email(to_email: str, first_name: str, token: str) -> None:
    link = f"{FRONTEND_URL}/verify?token={token}"
    _send_email(
        to_email,
        "Potvrda registracije",
        f"Zdravo {first_name},\n\n"
        f"Hvala na registraciji. Potvrdite svoj nalog klikom na link:\n{link}\n\n"
        "Link važi ograničeno vreme. Ako se niste registrovali, ignorišite ovu poruku.",
    )


def send_otp_email(to_email: str, first_name: str, otp: str) -> None:
    _send_email(
        to_email,
        "Kod za prijavu",
        f"Zdravo {first_name},\n\n"
        f"Vaš jednokratni kod za prijavu je: {otp}\n\n"
        f"Kod važi {OTP_EXPIRE_MINUTES} minuta. Ako niste pokušali da se prijavite, "
        "promenite lozinku.",
    )


def send_password_reset_email(to_email: str, first_name: str, token: str) -> None:
    link = f"{FRONTEND_URL}/reset-password?token={token}"
    _send_email(
        to_email,
        "Resetovanje lozinke",
        f"Zdravo {first_name},\n\n"
        f"Primili smo zahtev za resetovanje lozinke. Novu lozinku možete postaviti klikom na link:\n{link}\n\n"
        f"Link važi {PASSWORD_RESET_EXPIRE_MINUTES} minuta i može se iskoristiti samo jednom. "
        "Ako niste zatražili resetovanje lozinke, ignorišite ovu poruku.",
    )


def send_magic_link_email(to_email: str, first_name: str, token: str) -> None:
    link = f"{FRONTEND_URL}/magic-login?token={token}"
    _send_email(
        to_email,
        "Prijava putem magičnog linka",
        f"Zdravo {first_name},\n\n"
        f"Primili smo zahtev za prijavu bez lozinke. Prijavite se klikom na link:\n{link}\n\n"
        f"Link važi {MAGIC_LINK_EXPIRE_MINUTES} minuta i može se iskoristiti samo jednom. "
        "Ako niste zatražili prijavu, ignorišite ovu poruku.",
    )


def _format_period(minutes: int) -> str:
    if minutes % 1440 == 0:
        return f"{minutes // 1440} dana"
    return f"{minutes} minuta"


def send_password_expired_email(to_email: str, first_name: str) -> None:
    link = f"{FRONTEND_URL}/forgot-password"
    _send_email(
        to_email,
        "Lozinka je istekla",
        f"Zdravo {first_name},\n\n"
        f"Vaša lozinka je istekla jer nije menjana duže od {_format_period(PASSWORD_MAX_AGE_MINUTES)}, "
        "pa je prijava na sistem privremeno onemogućena.\n\n"
        f"Da biste ponovo mogli da se prijavite, postavite novu lozinku na:\n{link}\n\n"
        "Ako niste vi pokušali da se prijavite, preporučujemo da odmah promenite lozinku.",
    )

def send_quota_request_decision_email(
    to_email: str, first_name: str, approved: bool, requested_quota_bytes: int
) -> None:
    requested_gb = f"{requested_quota_bytes / 1024**3:g} GB"
    if approved:
        subject = "Zahtev za povećanje kvote je odobren"
        body = (
            f"Zdravo {first_name},\n\n"
            f"Vaš zahtev za povećanje kvote skladišta na {requested_gb} je odobren. "
            "Nova kvota je već aktivna."
        )
    else:
        subject = "Zahtev za povećanje kvote je odbijen"
        body = (
            f"Zdravo {first_name},\n\n"
            f"Vaš zahtev za povećanje kvote skladišta na {requested_gb} je odbijen. "
            "Kvota je ostala nepromenjena, a novi zahtev možete podneti na stranici „Kvota skladišta“."
        )
    _send_email(to_email, subject, body)
