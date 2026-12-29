from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Notification

events_bp = Blueprint("events", __name__, url_prefix="/internal/v1/events")

CONFIRMED_MESSAGE = (
    "Учебное бронирование подтверждено. "
    "Время и помещение доступны в личном кабинете."
)
CANCELLED_MESSAGE = (
    "Учебное бронирование отменено. "
    "Интервал снова доступен для бронирования."
)


def _extract_event(payload, expected_type):
    if not payload:
        return None, ("VALIDATION_ERROR", "Пустое событие")
    for field in ("event_id", "event_type", "booking_id", "room_id",
                  "starts_at", "ends_at"):
        if field not in payload:
            return None, ("VALIDATION_ERROR", f"Отсутствует поле {field}")
    if payload["event_type"] != expected_type:
        return None, ("INVALID_EVENT_TYPE", "Неверный тип события")
    return payload, None


def _handle_event(expected_type, message):
    payload = request.get_json(silent=True) or {}
    event, error = _extract_event(payload, expected_type)
    if error:
        code, msg = error
        return jsonify({"error": {"code": code, "message": msg}}), 400

    # Идемпотентность по event_id
    existing = Notification.query.filter_by(event_id=event["event_id"]).first()
    if existing:
        return jsonify(existing.to_dict()), 200

    note = Notification(
        event_id=event["event_id"],
        event_type=event["event_type"],
        booking_id=int(event["booking_id"]),
        room_id=int(event["room_id"]),
        message=message,
    )
    db.session.add(note)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = Notification.query.filter_by(event_id=event["event_id"]).first()
        if existing:
            return jsonify(existing.to_dict()), 200
        raise
    return jsonify(note.to_dict()), 201


@events_bp.post("/booking-confirmed")
def booking_confirmed():
    return _handle_event("BookingConfirmed", CONFIRMED_MESSAGE)


@events_bp.post("/booking-cancelled")
def booking_cancelled():
    return _handle_event("BookingCancelled", CANCELLED_MESSAGE)