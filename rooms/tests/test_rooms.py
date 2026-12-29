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


def _create_room(client, **overrides):
    payload = {
        "room_code": "ROOM-TEST-A",
        "name": "Учебная переговорная А",
        "location_code": "FLOOR-2-ZONE-A",
        "capacity": 8,
        "equipment": ["display", "video_conference"],
    }
    payload.update(overrides)
    return client.post("/api/v1/rooms", json=payload)


def _reserve(client, room_id, booking_id, starts, ends, attendees=4):
    return client.post(
        f"/internal/v1/rooms/{room_id}/reservations",
        json={
            "booking_id": booking_id,
            "starts_at": starts,
            "ends_at": ends,
            "attendees_count": attendees,
        },
    )


def test_create_and_list(client):
    r = _create_room(client)
    assert r.status_code == 201
    assert r.get_json()["room_code"] == "ROOM-TEST-A"
    listing = client.get("/api/v1/rooms").get_json()
    assert len(listing) == 1


def test_disable_room(client):
    room_id = _create_room(client).get_json()["id"]
    r = client.patch(f"/api/v1/rooms/{room_id}", json={"status": "maintenance"})
    assert r.status_code == 200
    assert r.get_json()["status"] == "maintenance"


def test_reserve_success(client):
    room_id = _create_room(client).get_json()["id"]
    r = _reserve(client, room_id, 1,
                 "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    assert r.status_code == 201
    assert r.get_json()["status"] == "active"


def test_inactive_room_rejected(client):
    room_id = _create_room(client, status="disabled").get_json()["id"]
    r = _reserve(client, room_id, 1,
                 "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "ROOM_NOT_ACTIVE"


def test_capacity_exceeded(client):
    room_id = _create_room(client, capacity=3).get_json()["id"]
    r = _reserve(client, room_id, 1,
                 "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z", attendees=5)
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "CAPACITY_EXCEEDED"


def test_full_and_partial_overlap(client):
    room_id = _create_room(client).get_json()["id"]
    _reserve(client, room_id, 1, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    # Полное пересечение
    r = _reserve(client, room_id, 2, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    assert r.status_code == 409
    # Частичное
    r = _reserve(client, room_id, 3, "2030-12-01T10:30:00Z", "2030-12-01T11:30:00Z")
    assert r.status_code == 409


def test_adjacent_intervals_allowed(client):
    room_id = _create_room(client).get_json()["id"]
    _reserve(client, room_id, 1, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    r = _reserve(client, room_id, 2, "2030-12-01T11:00:00Z", "2030-12-01T12:00:00Z")
    assert r.status_code == 201


def test_idempotent_reservation(client):
    room_id = _create_room(client).get_json()["id"]
    r1 = _reserve(client, room_id, 1, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    r2 = _reserve(client, room_id, 1, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.get_json()["reservation_id"] == r2.get_json()["reservation_id"]


def test_release_and_reuse(client):
    room_id = _create_room(client).get_json()["id"]
    res_id = _reserve(client, room_id, 1,
                      "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z").get_json()["reservation_id"]
    r = client.post(f"/internal/v1/reservations/{res_id}/release")
    assert r.status_code == 200
    assert r.get_json()["status"] == "released"
    # Повторное освобождение
    r2 = client.post(f"/internal/v1/reservations/{res_id}/release")
    assert r2.status_code == 200
    # Повторное бронирование того же интервала
    r3 = _reserve(client, room_id, 2, "2030-12-01T10:00:00Z", "2030-12-01T11:00:00Z")
    assert r3.status_code == 201