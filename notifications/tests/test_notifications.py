import pytest

from app import create_app
from config import Config
from extensions import db


class TestConfig(Config):
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    TESTING = True


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        with app.app_context():
            db.drop_all()
            db.create_all()
        yield c


def _event(event_id="evt-1", event_type="BookingConfirmed", booking_id=15):
    return {
        "event_id": event_id,
        "event_type": event_type,
        "booking_id": booking_id,
        "room_id": 1,
        "starts_at": "2030-12-01T10:00:00Z",
        "ends_at": "2030-12-01T11:30:00Z",
    }


def test_confirmed_notification(client):
    r = client.post("/internal/v1/events/booking-confirmed", json=_event())
    assert r.status_code == 201
    assert "подтверждено" in r.get_json()["message"]


def test_cancelled_notification(client):
    r = client.post("/internal/v1/events/booking-cancelled",
                    json=_event(event_type="BookingCancelled"))
    assert r.status_code == 201
    assert "отменено" in r.get_json()["message"]


def test_idempotent_event(client):
    r1 = client.post("/internal/v1/events/booking-confirmed", json=_event())
    r2 = client.post("/internal/v1/events/booking-confirmed", json=_event())
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.get_json()["id"] == r2.get_json()["id"]


def test_get_by_booking(client):
    client.post("/internal/v1/events/booking-confirmed", json=_event())
    r = client.get("/api/v1/bookings/15/notifications")
    assert r.status_code == 200
    assert len(r.get_json()) == 1


def test_no_extra_data_in_message(client):
    r = client.post("/internal/v1/events/booking-confirmed", json=_event())
    message = r.get_json()["message"]
    # Не должно быть названия помещения, имён, точного времени и т.п.
    assert "2030" not in message
    assert "ROOM" not in message
    assert "employee" not in message


def test_invalid_event_rejected(client):
    r = client.post("/internal/v1/events/booking-confirmed", json={"event_id": "x"})
    assert r.status_code == 400