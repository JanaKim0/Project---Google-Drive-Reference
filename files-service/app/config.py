import os

from dotenv import load_dotenv

from app.env import ConfigReader
from app.file_types import FILE_TYPES

load_dotenv()
config = ConfigReader()

MONGO_URI = config.url("MONGO_URI", ("mongodb://", "mongodb+srv://"))
MONGO_DB_NAME = config.text("MONGO_DB_NAME")

TLS_ENABLED = "TLS_CA_FILE" in os.environ
TLS_CA_FILE = config.text("TLS_CA_FILE") if TLS_ENABLED else ""
TLS_CERT_FILE = config.text("TLS_CERT_FILE") if TLS_ENABLED else ""
TLS_KEY_FILE = config.text("TLS_KEY_FILE") if TLS_ENABLED else ""

USERS_SERVICE_URL = config.url("USERS_SERVICE_URL", ("https://",) if TLS_ENABLED else ("http://",))
USERS_SERVICE_TIMEOUT_SECONDS = config.number("USERS_SERVICE_TIMEOUT_SECONDS")

S3_ENDPOINT = config.address("S3_ENDPOINT")
S3_ACCESS_KEY = config.secret("S3_ACCESS_KEY")
S3_SECRET_KEY = config.secret("S3_SECRET_KEY")
S3_BUCKET = config.text("S3_BUCKET")
S3_SECURE = config.boolean("S3_SECURE")
S3_CONNECT_TIMEOUT_SECONDS = config.number("S3_CONNECT_TIMEOUT_SECONDS")
S3_READ_TIMEOUT_SECONDS = config.number("S3_READ_TIMEOUT_SECONDS")
MAX_UPLOAD_SIZE_BYTES = config.integer("MAX_UPLOAD_SIZE_BYTES")
ALLOWED_FILE_EXTENSIONS = sorted(
    {extension.lower().lstrip(".") for extension in config.text_list("ALLOWED_FILE_EXTENSIONS")}
)
UNKNOWN_FILE_EXTENSIONS = [extension for extension in ALLOWED_FILE_EXTENSIONS if extension not in FILE_TYPES]
config.require(
    ("ALLOWED_FILE_EXTENSIONS",),
    not UNKNOWN_FILE_EXTENSIONS,
    f"ALLOWED_FILE_EXTENSIONS: tip nije podržan ({', '.join(UNKNOWN_FILE_EXTENSIONS)}); "
    f"podržani tipovi: {', '.join(FILE_TYPES)}",
)

INTERNAL_API_KEY = config.secret("INTERNAL_API_KEY", min_length=16)

SECURITY_LOG_FILE = os.environ.get("SECURITY_LOG_FILE")

config.check("Files")
