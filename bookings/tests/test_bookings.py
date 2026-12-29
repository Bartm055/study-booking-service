from datetime import datetime, timedelta, timezone
from unittest.mock import patch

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


def _future(hours=24):
    return datetime.now(timezone.utc) + timedelta(hours=hours)


def _payload(**overrides):
    start = _future()
    end = start + timedelta(hours=1)
    data = {
        "booking_reference": "BOOKING-TEST-001",
        "organizer_reference": "employee-test-001",
        "room_id": 1,
        "starts_at": start.isoformat().replace("+00:00", "Z"),
        "ends_at": end.isoformat().replace("+00:00", "Z"),
        "attendees_count": 4,
    }
    data.update(overrides)
    return data


FAKE_ROOM = {"id": 1, "room_code": "ROOM-TEST-A", "name": "Учебная переговорная А",
             "location_code": "FLOOR-2-ZONE-A", "capacity": 8,
             "equipment": ["display"], "status": "active"}


@patch("routes.bookings.notify_booking_confirmed")
@patch("routes.bookings.reserve_interval")
@patch("routes.bookings.get_room")
def test_successful_booking(mock_room, mock_reserve, mock_notify, client):
    mock_room.return_value = FAKE_ROOM
    mock_reserve.return_value = {"reservation_id": 42, "booking_id": 1, "room_id": 1,
                                 "status": "active"}
    r = client.post("/api/v1/bookings", json=_payload())
    assert r.status_code == 201
    body = r.get_json()
    assert body["status"] == "confirmed"
    assert body["room_name_snapshot"] == "Учебная переговорная А"
    mock_notify.assert_called_once()


def test_past_interval_rejected(client):
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    r = client.post("/api/v1/bookings", json=_payload(
        starts_at=past.isoformat().replace("+00:00", "Z"),
        ends_at=(past + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
    ))
    assert r.status_code == 400
    assert r.get_json()["error"]["code"] == "START_IN_PAST"


def test_invalid_interval_rejected(client):
    start = _future()
    r = client.post("/api/v1/bookings", json=_payload(
        starts_at=start.isoformat().replace("+00:00", "Z"),
        ends_at=start.isoformat().replace("+00:00", "Z"),
    ))
    assert r.status_code == 400


def test_too_long_interval_rejected(client):
    start = _future()
    end = start + timedelta(hours=9)
    r = client.post("/api/v1/bookings", json=_payload(
        starts_at=start.isoformat().replace("+00:00", "Z"),
        ends_at=end.isoformat().replace("+00:00", "Z"),
    ))
    assert r.status_code == 400
    assert r.get_json()["error"]["code"] == "INTERVAL_TOO_LONG"


@patch("routes.bookings.reserve_interval")
@patch("routes.bookings.get_room")
def test_conflict_rejected(mock_room, mock_reserve, client):
    from clients import ServiceError
    mock_room.return_value = FAKE_ROOM
    mock_reserve.side_effect = ServiceError("ROOM_TIME_CONFLICT", "Конфликт", 409)
    r = client.post("/api/v1/bookings", json=_payload())
    assert r.status_code == 409


@patch("routes.bookings.get_reservation_by_booking")
@patch("routes.bookings.reserve_interval")
@patch("routes.bookings.get_room")
def test_timeout_confirmation_unknown(mock_room, mock_reserve, mock_get_res, client):
    from clients import ServiceError
    mock_room.return_value = FAKE_ROOM
    mock_reserve.side_effect = ServiceError("ROOMS_TIMEOUT", "Таймаут")
    mock_get_res.return_value = None
    r = client.post("/api/v1/bookings", json=_payload())
    assert r.status_code == 202
    assert r.get_json()["status"] == "confirmation_unknown"


@patch("routes.bookings.notify_booking_cancelled")
@patch("routes.bookings.release_reservation")
@patch("routes.bookings.reserve_interval")
@patch("routes.bookings.get_room")
def test_successful_cancel(mock_room, mock_reserve, mock_release, mock_notify, client):
    mock_room.return_value = FAKE_ROOM
    mock_reserve.return_value = {"reservation_id": 42, "booking_id": 1, "room_id": 1,
                                 "status": "active"}
    mock_release.return_value = {"reservation_id": 42, "status": "released"}
    booking = client.post("/api/v1/bookings", json=_payload()).get_json()
    r = client.post(f"/api/v1/bookings/{booking['id']}/cancel")
    assert r.status_code == 200
    assert r.get_json()["status"] == "cancelled"
    # Повторная отмена не создаёт новое событие
    mock_notify.reset_mock()
    r2 = client.post(f"/api/v1/bookings/{booking['id']}/cancel")
    assert r2.status_code == 200
    mock_notify.assert_not_called()


@patch("routes.bookings.release_reservation")
@patch("routes.bookings.reserve_interval")
@patch("routes.bookings.get_room")
def test_cancel_pending_on_rooms_error(mock_room, mock_reserve, mock_release, client):
    from clients import ServiceError
    mock_room.return_value = FAKE_ROOM
    mock_reserve.return_value = {"reservation_id": 42, "booking_id": 1, "room_id": 1,
                                 "status": "active"}
    mock_release.side_effect = ServiceError("ROOMS_UNAVAILABLE", "down")
    booking = client.post("/api/v1/bookings", json=_payload()).get_json()
    r = client.post(f"/api/v1/bookings/{booking['id']}/cancel")
    assert r.status_code == 202
    assert r.get_json()["status"] == "cancellation_pending"