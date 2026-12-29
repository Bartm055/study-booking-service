import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request

from clients import (
    ServiceError,
    get_reservation_by_booking,
    get_room,
    notify_booking_cancelled,
    notify_booking_confirmed,
    release_reservation,
    reserve_interval,
)
from extensions import db
from models import Booking

bookings_bp = Blueprint("bookings", __name__, url_prefix="/api/v1")

MAX_DURATION = timedelta(hours=8)


def _parse_iso(value: str) -> datetime:
    if not value:
        raise ValueError("empty")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(timezone.utc)


@bookings_bp.post("/bookings")
def create_booking():

    """
    Создать бронирование
    ---
    tags:
      - bookings
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - booking_reference
            - organizer_reference
            - room_id
            - starts_at
            - ends_at
            - attendees_count
          properties:
            booking_reference:
              type: string
              example: "BOOKING-TEST-001"
            organizer_reference:
              type: string
              example: "employee-test-001"
            room_id:
              type: integer
              example: 1
            starts_at:
              type: string
              example: "2030-12-01T10:00:00Z"
            ends_at:
              type: string
              example: "2030-12-01T11:30:00Z"
            attendees_count:
              type: integer
              example: 6
    responses:
      201:
        description: Бронирование подтверждено
      400:
        description: Ошибка валидации
      409:
        description: Конфликт интервалов или превышение вместимости
    """

    payload = request.get_json(silent=True) or {}
    required = ["booking_reference", "organizer_reference", "room_id",
                "starts_at", "ends_at", "attendees_count"]
    if any(f not in payload for f in required):
        return jsonify({"error": {"code": "VALIDATION_ERROR",
                                  "message": "Не хватает обязательных полей"}}), 400

    # Идемпотентность по booking_reference
    existing = Booking.query.filter_by(booking_reference=payload["booking_reference"]).first()
    if existing:
        return jsonify(existing.to_dict()), 200

    try:
        starts_at = _parse_iso(payload["starts_at"])
        ends_at = _parse_iso(payload["ends_at"])
    except ValueError:
        return jsonify({"error": {"code": "INVALID_TIME",
                                  "message": "Время должно содержать часовой пояс"}}), 400

    now = datetime.now(timezone.utc)
    if starts_at <= now:
        return jsonify({"error": {"code": "START_IN_PAST",
                                  "message": "Время начала должно быть в будущем"}}), 400
    if starts_at >= ends_at:
        return jsonify({"error": {"code": "INVALID_INTERVAL",
                                  "message": "starts_at должен быть меньше ends_at"}}), 400
    if ends_at - starts_at > MAX_DURATION:
        return jsonify({"error": {"code": "INTERVAL_TOO_LONG",
                                  "message": "Максимальная длительность — 8 часов"}}), 400
    if int(payload["attendees_count"]) <= 0:
        return jsonify({"error": {"code": "INVALID_ATTENDEES",
                                  "message": "attendees_count должен быть > 0"}}), 400

    booking = Booking(
        booking_reference=payload["booking_reference"],
        organizer_reference=payload["organizer_reference"],
        room_id=int(payload["room_id"]),
        starts_at=starts_at,
        ends_at=ends_at,
        attendees_count=int(payload["attendees_count"]),
        status="pending",
    )
    db.session.add(booking)
    db.session.commit()

    # Получить данные помещения
    try:
        room = get_room(booking.room_id)
    except ServiceError as e:
        booking.status = "rejected"
        db.session.commit()
        return jsonify({"error": {"code": e.code, "message": e.message}}), e.status

    # Резервирование
    try:
        reservation = reserve_interval(
            room_id=booking.room_id,
            booking_id=booking.id,
            starts_at=starts_at,
            ends_at=ends_at,
            attendees=booking.attendees_count,
        )
    except ServiceError as e:
        if e.code == "ROOMS_TIMEOUT":
            # Проверяем, не успело ли резервирование создаться
            try:
                existing_res = get_reservation_by_booking(booking.id)
            except ServiceError:
                existing_res = None
            if existing_res:
                reservation = existing_res
            else:
                booking.status = "confirmation_unknown"
                db.session.commit()
                return jsonify(booking.to_dict()), 202
        elif e.code in ("ROOM_TIME_CONFLICT", "CAPACITY_EXCEEDED", "ROOM_NOT_ACTIVE"):
            booking.status = "rejected"
            db.session.commit()
            return jsonify({"error": {"code": e.code, "message": e.message}}), 409
        else:
            booking.status = "rejected"
            db.session.commit()
            return jsonify({"error": {"code": e.code, "message": e.message}}), e.status

    # Сохраняем снимок и подтверждаем
    booking.reservation_id = reservation["reservation_id"]
    booking.room_name_snapshot = room["name"]
    booking.room_capacity_snapshot = room["capacity"]
    booking.status = "confirmed"
    db.session.commit()

    event_id = str(uuid.uuid4())
    notify_booking_confirmed(booking.to_dict(), event_id)

    return jsonify(booking.to_dict()), 201


@bookings_bp.get("/bookings/<int:booking_id>")
def get_booking(booking_id):

    """
    Получить бронирование по ID
    ---
    tags:
      - bookings
    parameters:
      - in: path
        name: booking_id
        type: integer
        required: true
    responses:
      200:
        description: Данные бронирования
      404:
        description: Бронирование не найдено
    """

    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify({"error": {"code": "BOOKING_NOT_FOUND",
                                  "message": "Бронирование не найдено"}}), 404
    return jsonify(booking.to_dict())


@bookings_bp.get("/users/<organizer_reference>/bookings")
def user_bookings(organizer_reference):

    """
    Получить историю бронирований организатора
    ---
    tags:
      - bookings
    parameters:
      - in: path
        name: organizer_reference
        type: string
        required: true
        example: "employee-test-001"
    responses:
      200:
        description: Список бронирований пользователя
    """

    bookings = (Booking.query
                .filter_by(organizer_reference=organizer_reference)
                .order_by(Booking.id)
                .all())
    return jsonify([b.to_dict() for b in bookings])


@bookings_bp.post("/bookings/<int:booking_id>/cancel")
def cancel_booking(booking_id):

    """
    Отменить бронирование
    ---
    tags:
      - bookings
    parameters:
      - in: path
        name: booking_id
        type: integer
        required: true
    responses:
      200:
        description: Бронирование отменено
      202:
        description: Отмена в процессе (cancellation_pending)
      404:
        description: Бронирование не найдено
      409:
        description: Недопустимый статус для отмены
    """

    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify({"error": {"code": "BOOKING_NOT_FOUND",
                                  "message": "Бронирование не найдено"}}), 404

    if booking.status == "cancelled":
        return jsonify(booking.to_dict()), 200
    if booking.status not in ("confirmed", "cancellation_pending", "confirmation_unknown"):
        return jsonify({"error": {"code": "INVALID_STATUS",
                                  "message": f"Нельзя отменить бронирование в статусе {booking.status}"}}), 409

    if booking.status == "confirmation_unknown":
        # Сначала нужно выяснить, было ли резервирование
        try:
            reservation = get_reservation_by_booking(booking.id)
        except ServiceError:
            booking.status = "cancellation_pending"
            db.session.commit()
            return jsonify(booking.to_dict()), 202
        if reservation:
            booking.reservation_id = reservation["reservation_id"]
            booking.status = "confirmed"
            db.session.commit()

    if booking.reservation_id is None:
        booking.status = "cancelled"
        db.session.commit()
        return jsonify(booking.to_dict()), 200

    try:
        release_reservation(booking.reservation_id)
    except ServiceError:
        booking.status = "cancellation_pending"
        db.session.commit()
        return jsonify(booking.to_dict()), 202

    booking.status = "cancelled"
    db.session.commit()

    event_id = str(uuid.uuid4())
    notify_booking_cancelled(booking.to_dict(), event_id)

    return jsonify(booking.to_dict()), 200