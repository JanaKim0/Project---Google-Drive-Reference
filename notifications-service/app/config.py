import os

from dotenv import load_dotenv

from app.env import ConfigReader

load_dotenv()
config = ConfigReader()

CASSANDRA_HOSTS = config.text_list("CASSANDRA_HOSTS")
CASSANDRA_PORT = config.integer("CASSANDRA_PORT", maximum=65535)
CASSANDRA_CONNECT_TIMEOUT_SECONDS = config.number("CASSANDRA_CONNECT_TIMEOUT_SECONDS")
CASSANDRA_KEYSPACE = config.identifier("CASSANDRA_KEYSPACE")

TLS_ENABLED = "TLS_CA_FILE" in os.environ
TLS_CA_FILE = config.text("TLS_CA_FILE") if TLS_ENABLED else ""
TLS_CERT_FILE = config.text("TLS_CERT_FILE") if TLS_ENABLED else ""
TLS_KEY_FILE = config.text("TLS_KEY_FILE") if TLS_ENABLED else ""

USERS_SERVICE_URL = config.url("USERS_SERVICE_URL", ("https://",) if TLS_ENABLED else ("http://",))
USERS_SERVICE_TIMEOUT_SECONDS = config.number("USERS_SERVICE_TIMEOUT_SECONDS")

SECURITY_LOG_FILE = os.environ.get("SECURITY_LOG_FILE")

config.check("Notifications")
