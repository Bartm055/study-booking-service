import logging
import uuid
from datetime import datetime

import httpx
from flask import current_app

logger = logging.getLogger(__name__)


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _timeout():
    return current_app.config["REQUEST_TIMEOUT_SECONDS"]


def _correlation_id():
    return f"req-{uuid.uuid4().hex[:12]}"


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def get_room(room_id: int) -> dict:
    url = f"{current_app.config['ROOMS_SERVICE_URL']}/api/v1/rooms/{room_id}"
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.get(url, headers={"X-Correlation-ID": _correlation_id()})
    except httpx.HTTPError as e:
        raise ServiceError("ROOMS_UNAVAILABLE", f"Rooms недоступен: {e}")
    if r.status_code == 404:
        raise ServiceError("ROOM_NOT_FOUND", "Помещение не найдено", 404)
    if r.status_code >= 500:
        raise ServiceError("ROOMS_UNAVAILABLE", "Rooms недоступен")
    r.raise_for_status()
    return r.json()


def reserve_interval(room_id: int, booking_id: int, starts_at: datetime,
                     ends_at: datetime, attendees: int) -> dict:
    url = f"{current_app.config['ROOMS_SERVICE_URL']}/internal/v1/rooms/{room_id}/reservations"
    payload = {
        "booking_id": booking_id,
        "starts_at": starts_at.isoformat().replace("+00:00", "Z"),
        "ends_at": ends_at.isoformat().replace("+00:00", "Z"),
        "attendees_count": attendees,
    }
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.post(url, json=payload, headers={"X-Correlation-ID": _correlation_id()})
    except httpx.TimeoutException:
        raise ServiceError("ROOMS_TIMEOUT", "Таймаут Rooms")
    except httpx.HTTPError as e:
        raise ServiceError("ROOMS_UNAVAILABLE", f"Rooms недоступен: {e}")

    if r.status_code in (200, 201):
        return r.json()
    if r.status_code == 409:
        body = r.json()
        code = body.get("error", {}).get("code", "ROOM_TIME_CONFLICT")
        raise ServiceError(code, body.get("error", {}).get("message", "Конфликт"), 409)
    if r.status_code == 404:
        raise ServiceError("ROOM_NOT_FOUND", "Помещение не найдено", 404)
    raise ServiceError("ROOMS_ERROR", f"Неожиданный ответ Rooms: {r.status_code}")


def get_reservation_by_booking(booking_id: int) -> dict | None:
    url = f"{current_app.config['ROOMS_SERVICE_URL']}/internal/v1/bookings/{booking_id}/reservation"
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.get(url, headers={"X-Correlation-ID": _correlation_id()})
    except httpx.HTTPError:
        raise ServiceError("ROOMS_UNAVAILABLE", "Rooms недоступен")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def release_reservation(reservation_id: int) -> dict:
    url = f"{current_app.config['ROOMS_SERVICE_URL']}/internal/v1/reservations/{reservation_id}/release"
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.post(url, headers={"X-Correlation-ID": _correlation_id()})
    except httpx.HTTPError as e:
        raise ServiceError("ROOMS_UNAVAILABLE", f"Rooms недоступен: {e}")
    if r.status_code >= 500:
        raise ServiceError("ROOMS_UNAVAILABLE", "Rooms недоступен")
    r.raise_for_status()
    return r.json()


def notify_booking_confirmed(booking: dict, event_id: str) -> None:
    url = f"{current_app.config['NOTIFICATIONS_SERVICE_URL']}/internal/v1/events/booking-confirmed"
    payload = {
        "event_id": event_id,
        "event_type": "BookingConfirmed",
        "booking_id": booking["id"],
        "room_id": booking["room_id"],
        "starts_at": booking["starts_at"],
        "ends_at": booking["ends_at"],
    }
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.post(url, json=payload, headers={"X-Correlation-ID": _correlation_id()})
        if r.status_code >= 400:
            logger.warning("Notifications responded %s", r.status_code)
    except httpx.HTTPError as e:
        # Notifications не влияет на подтверждение
        logger.warning("Notifications недоступен: %s", e)


def notify_booking_cancelled(booking: dict, event_id: str) -> None:
    url = f"{current_app.config['NOTIFICATIONS_SERVICE_URL']}/internal/v1/events/booking-cancelled"
    payload = {
        "event_id": event_id,
        "event_type": "BookingCancelled",
        "booking_id": booking["id"],
        "room_id": booking["room_id"],
        "starts_at": booking["starts_at"],
        "ends_at": booking["ends_at"],
    }
    try:
        with httpx.Client(timeout=_timeout()) as client:
            r = client.post(url, json=payload, headers={"X-Correlation-ID": _correlation_id()})
        if r.status_code >= 400:
            logger.warning("Notifications responded %s", r.status_code)
    except httpx.HTTPError as e:
        logger.warning("Notifications недоступен: %s", e)