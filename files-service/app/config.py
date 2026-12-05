import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.environ["MONGO_URI"]
MONGO_DB_NAME = os.environ["MONGO_DB_NAME"]
USERS_SERVICE_URL = os.environ["USERS_SERVICE_URL"]
USERS_SERVICE_TIMEOUT_SECONDS = float(os.environ["USERS_SERVICE_TIMEOUT_SECONDS"])
FRONTEND_URL = os.environ["FRONTEND_URL"]

S3_ENDPOINT = os.environ["S3_ENDPOINT"]
S3_ACCESS_KEY = os.environ["S3_ACCESS_KEY"]
S3_SECRET_KEY = os.environ["S3_SECRET_KEY"]
S3_BUCKET = os.environ["S3_BUCKET"]
S3_SECURE = os.environ["S3_SECURE"].lower() == "true"
MAX_UPLOAD_SIZE_BYTES = int(os.environ["MAX_UPLOAD_SIZE_BYTES"])

INTERNAL_API_KEY = os.environ["INTERNAL_API_KEY"]