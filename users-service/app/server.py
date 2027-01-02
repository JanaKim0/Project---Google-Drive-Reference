import os
import ssl

import uvicorn

from app.security_log import log_security_event


class LoggedSSLObject(ssl.SSLObject):
    def do_handshake(self) -> None:
        try:
            super().do_handshake()
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
            raise
        except ssl.SSLError as e:
            log_security_event("TLS_CONNECTION_FAILED", direction="INCOMING", reason=e.reason)
            raise


def create_ssl_context(config, default_factory) -> ssl.SSLContext:
    context = default_factory()
    context.sslobject_class = LoggedSSLObject
    return context


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.environ["PORT"]),
        ssl_certfile=os.environ["TLS_CERT_FILE"],
        ssl_keyfile=os.environ["TLS_KEY_FILE"],
        ssl_ca_certs=os.environ["TLS_CA_FILE"],
        ssl_cert_reqs=ssl.CERT_REQUIRED,
        ssl_context_factory=create_ssl_context,
    )