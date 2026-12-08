from dotenv import load_dotenv

from app.env import ConfigReader

load_dotenv()
config = ConfigReader()

MONGO_URI = config.url("MONGO_URI", ("mongodb://", "mongodb+srv://"))
MONGO_DB_NAME = config.text("MONGO_DB_NAME")

VERIFICATION_TOKEN_EXPIRE_MINUTES = config.integer("VERIFICATION_TOKEN_EXPIRE_MINUTES")
OTP_EXPIRE_MINUTES = config.integer("OTP_EXPIRE_MINUTES")
OTP_MAX_ATTEMPTS = config.integer("OTP_MAX_ATTEMPTS")
PASSWORD_MIN_AGE_MINUTES = config.integer("PASSWORD_MIN_AGE_MINUTES", minimum=0)
PASSWORD_MAX_AGE_MINUTES = config.integer("PASSWORD_MAX_AGE_MINUTES")
PASSWORD_EXPIRY_WARNING_MINUTES = config.integer("PASSWORD_EXPIRY_WARNING_MINUTES", minimum=0)
PASSWORD_RESET_EXPIRE_MINUTES = config.integer("PASSWORD_RESET_EXPIRE_MINUTES")

# HS256 zahteva ključ od najmanje 256 bita (32 bajta).
JWT_SECRET = config.secret("JWT_SECRET", min_length=32)
JWT_ALGORITHM = config.choice("JWT_ALGORITHM", ("HS256", "HS384", "HS512"))
JWT_EXPIRE_MINUTES = config.integer("JWT_EXPIRE_MINUTES")

SMTP_HOST = config.text("SMTP_HOST")
SMTP_PORT = config.integer("SMTP_PORT", maximum=65535)
SMTP_FROM = config.email("SMTP_FROM")
SMTP_TIMEOUT_SECONDS = config.number("SMTP_TIMEOUT_SECONDS")
FRONTEND_URL = config.url("FRONTEND_URL")

DEFAULT_STORAGE_QUOTA_BYTES = config.integer("DEFAULT_STORAGE_QUOTA_BYTES")

INTERNAL_API_KEY = config.secret("INTERNAL_API_KEY", min_length=16)

config.require(
    ("PASSWORD_MIN_AGE_MINUTES", "PASSWORD_MAX_AGE_MINUTES"),
    PASSWORD_MIN_AGE_MINUTES < PASSWORD_MAX_AGE_MINUTES,
    "PASSWORD_MIN_AGE_MINUTES mora biti manji od PASSWORD_MAX_AGE_MINUTES",
)
config.require(
    ("PASSWORD_EXPIRY_WARNING_MINUTES", "PASSWORD_MAX_AGE_MINUTES"),
    PASSWORD_EXPIRY_WARNING_MINUTES < PASSWORD_MAX_AGE_MINUTES,
    "PASSWORD_EXPIRY_WARNING_MINUTES mora biti manji od PASSWORD_MAX_AGE_MINUTES",
)

config.check("Users")