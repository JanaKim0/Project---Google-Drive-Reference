import logging
import re
import threading

from cassandra import OperationTimedOut, RequestExecutionException
from cassandra.cluster import Cluster, NoHostAvailable, Session
from cassandra.query import PreparedStatement

from app.config import (
    CASSANDRA_CONNECT_TIMEOUT_SECONDS,
    CASSANDRA_HOSTS,
    CASSANDRA_KEYSPACE,
    CASSANDRA_PORT,
)

logger = logging.getLogger(__name__)

if not re.fullmatch(r"[a-z_][a-z0-9_]{0,47}", CASSANDRA_KEYSPACE):
    raise RuntimeError("CASSANDRA_KEYSPACE sme sadržati samo mala slova, cifre i donju crtu.")

DATABASE_ERRORS = (NoHostAvailable, OperationTimedOut, RequestExecutionException)

CREATE_KEYSPACE = (
    f"CREATE KEYSPACE IF NOT EXISTS {CASSANDRA_KEYSPACE} "
    "WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1}"
)

CREATE_NOTIFICATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS notifications_by_user (
    user_id text,
    notification_id timeuuid,
    type text,
    message text,
    is_read boolean,
    PRIMARY KEY ((user_id), notification_id)
) WITH CLUSTERING ORDER BY (notification_id DESC)
"""

_lock = threading.Lock()
_cluster: Cluster | None = None
_session: Session | None = None
_prepared: dict[str, PreparedStatement] = {}


class DatabaseUnavailableError(Exception):
    pass


def get_session() -> Session:
    global _cluster, _session
    if _session is not None:
        return _session

    with _lock:
        if _session is not None:
            return _session

        cluster = Cluster(CASSANDRA_HOSTS, port=CASSANDRA_PORT, connect_timeout=CASSANDRA_CONNECT_TIMEOUT_SECONDS)
        try:
            session = cluster.connect()
            session.execute(CREATE_KEYSPACE)
            session.set_keyspace(CASSANDRA_KEYSPACE)
            session.execute(CREATE_NOTIFICATIONS_TABLE)
        except DATABASE_ERRORS as e:
            cluster.shutdown()
            raise DatabaseUnavailableError from e

        _cluster, _session = cluster, session
        return session


def prepare(query: str) -> tuple[Session, PreparedStatement]:
    session = get_session()
    statement = _prepared.get(query)
    if statement is None:
        statement = session.prepare(query)
        _prepared[query] = statement
    return session, statement


def ensure_schema() -> None:
    try:
        get_session()
    except DatabaseUnavailableError as e:
        logger.warning("Cassandra trenutno nije dostupna: %s", e.__cause__)


def shutdown() -> None:
    if _cluster is not None:
        _cluster.shutdown()