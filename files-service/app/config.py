from dotenv import load_dotenv

from app.env import ConfigReader

load_dotenv()
config = ConfigReader()

MONGO_URI = config.url("MONGO_URI", ("mongodb://", "mongodb+srv://"))
MONGO_DB_NAME = config.text("MONGO_DB_NAME")
USERS_SERVICE_URL = config.url("USERS_SERVICE_URL")
USERS_SERVICE_TIMEOUT_SECONDS = config.number("USERS_SERVICE_TIMEOUT_SECONDS")

S3_ENDPOINT = config.address("S3_ENDPOINT")
S3_ACCESS_KEY = config.secret("S3_ACCESS_KEY")
S3_SECRET_KEY = config.secret("S3_SECRET_KEY")
S3_BUCKET = config.text("S3_BUCKET")
S3_SECURE = config.boolean("S3_SECURE")
S3_CONNECT_TIMEOUT_SECONDS = config.number("S3_CONNECT_TIMEOUT_SECONDS")
S3_READ_TIMEOUT_SECONDS = config.number("S3_READ_TIMEOUT_SECONDS")
MAX_UPLOAD_SIZE_BYTES = config.integer("MAX_UPLOAD_SIZE_BYTES")

INTERNAL_API_KEY = config.secret("INTERNAL_API_KEY", min_length=16)

config.check("Files")