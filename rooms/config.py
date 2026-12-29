import os


class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///rooms.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "5"))
    MAX_CONTENT_LENGTH = 64 * 1024  # 64 KB