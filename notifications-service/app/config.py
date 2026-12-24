from dotenv import load_dotenv

from app.env import ConfigReader

load_dotenv()
config = ConfigReader()

CASSANDRA_HOSTS = config.text_list("CASSANDRA_HOSTS")
CASSANDRA_PORT = config.integer("CASSANDRA_PORT", maximum=65535)
CASSANDRA_CONNECT_TIMEOUT_SECONDS = config.number("CASSANDRA_CONNECT_TIMEOUT_SECONDS")
# Naziv keyspace-a se ugrađuje u CQL naredbu, pa sme sadržati samo bezbedne znakove.
CASSANDRA_KEYSPACE = config.identifier("CASSANDRA_KEYSPACE")
USERS_SERVICE_URL = config.url("USERS_SERVICE_URL")
USERS_SERVICE_TIMEOUT_SECONDS = config.number("USERS_SERVICE_TIMEOUT_SECONDS")

config.check("Notifications")