import uuid
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Reservation, Room

internal_bp = Blueprint("internal", __name__, url_prefix="/internal/v1")


def _parse_iso(value):
    if not value:
        return None
    # Приводим Z к +00:00
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(timezone.utc)


@internal_bp.post("/rooms/<int:room_id>/reservations")
def reserve(room_id):
    payload = request.get_json(silent=True) or {}
    required = ["booking_id", "starts_at", "ends_at", "attendees_count"]
    if any(f not in payload for f in required):
        return jsonify({"error": {"code": "VALIDATION_ERROR",
                                  "message": "Не хватает обязательных полей"}}), 400

    try:
        starts_at = _parse_iso(payload["starts_at"])
        ends_at = _parse_iso(payload["ends_at"])
    except ValueError:
        return jsonify({"error": {"code": "INVALID_TIME",
                                  "message": "Время должно содержать часовой пояс"}}), 400

    if starts_at >= ends_at:
        return jsonify({"error": {"code": "INVALID_INTERVAL",
                                  "message": "starts_at должен быть меньше ends_at"}}), 400

    # Идемпотентность по booking_id
    existing = Reservation.query.filter_by(booking_id=payload["booking_id"]).first()
    if existing:
        return jsonify(existing.to_dict()), 200

    room = db.session.get(Room, room_id)
    if not room:
        return jsonify({"error": {"code": "ROOM_NOT_FOUND", "message": "Помещение не найдено"}}), 404
    if room.status != "active":
        return jsonify({"error": {"code": "ROOM_NOT_ACTIVE",
                                  "message": "Помещение недоступно для бронирования"}}), 409
    if int(payload["attendees_count"]) > room.capacity:
        return jsonify({"error": {"code": "CAPACITY_EXCEEDED",
                                  "message": "Количество участников превышает вместимость"}}), 409

    # Атомарная проверка пересечений с блокировкой строк
    # В PostgreSQL используем SELECT ... FOR UPDATE для сериализации
    conflict = (
        Reservation.query
        .filter(Reservation.room_id == room_id)
        .filter(Reservation.status == "active")
        .filter(Reservation.starts_at < ends_at)
        .filter(Reservation.ends_at > starts_at)
        .with_for_update()
        .first()
    )
    if conflict:
        return jsonify({"error": {"code": "ROOM_TIME_CONFLICT",
                                  "message": "Выбранный интервал пересекается с существующим бронированием"}}), 409

    reservation = Reservation(
        booking_id=payload["booking_id"],
        room_id=room_id,
        starts_at=starts_at,
        ends_at=ends_at,
        attendees_count=int(payload["attendees_count"]),
        status="active",
    )
    db.session.add(reservation)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # Гонка по уникальному booking_id — вернуть существующий
        existing = Reservation.query.filter_by(booking_id=payload["booking_id"]).first()
        if existing:
            return jsonify(existing.to_dict()), 200
        return jsonify({"error": {"code": "RESERVATION_CONFLICT",
                                  "message": "Конкурентное резервирование"}}), 409

    return jsonify(reservation.to_dict()), 201


@internal_bp.get("/bookings/<int:booking_id>/reservation")
def get_by_booking(booking_id):
    reservation = Reservation.query.filter_by(booking_id=booking_id).first()
    if not reservation:
        return jsonify({"error": {"code": "RESERVATION_NOT_FOUND",
                                  "message": "Резервирование не найдено"}}), 404
    return jsonify(reservation.to_dict())


@internal_bp.post("/reservations/<int:reservation_id>/release")
def release(reservation_id):
    reservation = db.session.get(Reservation, reservation_id)
    if not reservation:
        return jsonify({"error": {"code": "RESERVATION_NOT_FOUND",
                                  "message": "Резервирование не найдено"}}), 404

    if reservation.status == "released":
        return jsonify(reservation.to_dict()), 200

    reservation.status = "released"
    db.session.commit()
    return jsonify(reservation.to_dict()), 200