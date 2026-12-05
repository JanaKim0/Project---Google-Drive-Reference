import os
from dotenv import load_dotenv

load_dotenv()

CASSANDRA_HOSTS = [host.strip() for host in os.environ["CASSANDRA_HOSTS"].split(",") if host.strip()]
CASSANDRA_PORT = int(os.environ["CASSANDRA_PORT"])
CASSANDRA_KEYSPACE = os.environ["CASSANDRA_KEYSPACE"]
USERS_SERVICE_URL = os.environ["USERS_SERVICE_URL"]
USERS_SERVICE_TIMEOUT_SECONDS = float(os.environ["USERS_SERVICE_TIMEOUT_SECONDS"])
FRONTEND_URL = os.environ["FRONTEND_URL"]