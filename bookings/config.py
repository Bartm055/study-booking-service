import os


class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///bookings.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    ROOMS_SERVICE_URL = os.getenv("ROOMS_SERVICE_URL", "http://localhost:5001")
    NOTIFICATIONS_SERVICE_URL = os.getenv("NOTIFICATIONS_SERVICE_URL", "http://localhost:5003")
    REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "5"))
    MAX_CONTENT_LENGTH = 64 * 1024