"""Čitanje i provera konfiguracije iz promenljivih okruženja.

Greške se skupljaju za sve parametre i prijavljuju odjednom, a servis se ne
pokreće ako bilo koji parametar nedostaje ili ima neispravnu vrednost.
Vrednosti tajnih parametara se nikada ne ispisuju.
"""
import os
import re

IDENTIFIER_REGEX = re.compile(r"[a-z_][a-z0-9_]{0,47}")
EMAIL_REGEX = re.compile(r"[^\s@]+@[^\s@]+")


class ConfigReader:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self._invalid: set[str] = set()

    def _error(self, name: str, message: str) -> None:
        self.errors.append(f"{name}: {message}")
        self._invalid.add(name)

    def _raw(self, name: str) -> str | None:
        value = os.environ.get(name, "").strip()
        if not value:
            self._error(name, "vrednost nije zadata")
            return None
        return value

    def text(self, name: str) -> str:
        return self._raw(name) or ""

    def secret(self, name: str, min_length: int = 1) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        if len(value) < min_length:
            self._error(name, f"mora imati najmanje {min_length} karaktera")
        return value

    def integer(self, name: str, minimum: int = 1, maximum: int | None = None) -> int:
        value = self._raw(name)
        if value is None:
            return 0
        try:
            number = int(value)
        except ValueError:
            self._error(name, f"mora biti ceo broj (zadato: {value!r})")
            return 0
        if number < minimum or (maximum is not None and number > maximum):
            limit = f"između {minimum} i {maximum}" if maximum is not None else f"najmanje {minimum}"
            self._error(name, f"mora biti {limit} (zadato: {number})")
        return number

    def number(self, name: str) -> float:
        value = self._raw(name)
        if value is None:
            return 0.0
        try:
            number = float(value)
        except ValueError:
            self._error(name, f"mora biti broj (zadato: {value!r})")
            return 0.0
        if not number > 0:
            self._error(name, f"mora biti veći od 0 (zadato: {value})")
        return number

    def boolean(self, name: str) -> bool:
        value = self._raw(name)
        if value is None:
            return False
        if value.lower() not in ("true", "false"):
            self._error(name, f"mora biti true ili false (zadato: {value!r})")
        return value.lower() == "true"

    def choice(self, name: str, options: tuple[str, ...]) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        if value not in options:
            self._error(name, f"dozvoljene vrednosti su {', '.join(options)} (zadato: {value!r})")
        return value

    def url(self, name: str, schemes: tuple[str, ...] = ("http://", "https://")) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        if not value.startswith(schemes) or len(value) <= len(value.split("://")[0]) + 3:
            self._error(name, f"mora počinjati sa {' ili '.join(schemes)} (zadato: {value!r})")
        return value

    def address(self, name: str) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        host, _, port = value.rpartition(":")
        if "://" in value or not host or not port.isdigit() or not 1 <= int(port) <= 65535:
            self._error(name, f"mora biti u obliku host:port, bez http:// (zadato: {value!r})")
        return value

    def email(self, name: str) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        if not EMAIL_REGEX.fullmatch(value):
            self._error(name, f"mora biti imejl adresa (zadato: {value!r})")
        return value

    def identifier(self, name: str) -> str:
        value = self._raw(name)
        if value is None:
            return ""
        if not IDENTIFIER_REGEX.fullmatch(value):
            self._error(name, "sme sadržati samo mala slova, cifre i donju crtu (najviše 48 karaktera)")
        return value

    def text_list(self, name: str) -> list[str]:
        value = self._raw(name)
        if value is None:
            return []
        items = [item.strip() for item in value.split(",") if item.strip()]
        if not items:
            self._error(name, "mora sadržati bar jednu vrednost")
        return items

    def require(self, names: tuple[str, ...], condition: bool, message: str) -> None:
        """Provera odnosa između parametara; preskače se ako neki od njih već ima grešku."""
        if not self._invalid.intersection(names) and not condition:
            self.errors.append(message)

    def check(self, service_name: str) -> None:
        if self.errors:
            lines = "\n".join(f"  - {error}" for error in self.errors)
            raise SystemExit(
                f"Konfiguracija servisa {service_name} nije ispravna:\n{lines}\n"
                "Proverite .env (lokalno pokretanje) ili .env.docker (Docker)."
            )