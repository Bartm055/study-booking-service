from flask import Blueprint, jsonify, request

from extensions import db
from models import Room

rooms_bp = Blueprint("rooms", __name__, url_prefix="/api/v1/rooms")

ALLOWED_STATUSES = {"active", "maintenance", "disabled"}


@rooms_bp.get("")
def list_rooms():

    """
    Получить список всех переговорных комнат
    ---
    tags:
      - rooms
    responses:
      200:
        description: Список комнат
    """

    rooms = Room.query.order_by(Room.id).all()
    return jsonify([r.to_dict() for r in rooms])


@rooms_bp.post("")
def create_room():

    """
    Создать новую переговорную комнату
    ---
    tags:
      - rooms
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            room_code:
              type: string
              example: "ROOM-TEST-A"
            name:
              type: string
              example: "Учебная переговорная А"
            location_code:
              type: string
              example: "FLOOR-2-ZONE-A"
            capacity:
              type: integer
              example: 8
            equipment:
              type: array
              items:
                type: string
              example: ["display", "video_conference"]
    responses:
      201:
        description: Комната создана
      400:
        description: Ошибка валидации
      409:
        description: room_code уже существует
    """

    payload = request.get_json(silent=True) or {}
    required = ["room_code", "name", "location_code", "capacity"]
    if any(f not in payload for f in required):
        return jsonify({"error": {"code": "VALIDATION_ERROR",
                                  "message": "Не хватает обязательных полей"}}), 400

    if Room.query.filter_by(room_code=payload["room_code"]).first():
        return jsonify({"error": {"code": "ROOM_CODE_CONFLICT",
                                  "message": "room_code уже существует"}}), 409

    room = Room(
        room_code=payload["room_code"],
        name=payload["name"],
        location_code=payload["location_code"],
        capacity=int(payload["capacity"]),
        equipment=payload.get("equipment", []),
        status=payload.get("status", "active"),
    )
    db.session.add(room)
    db.session.commit()
    return jsonify(room.to_dict()), 201


@rooms_bp.get("/<int:room_id>")
def get_room(room_id):

    """
    Получить комнату по ID
    ---
    tags:
      - rooms
    parameters:
      - in: path
        name: room_id
        type: integer
        required: true
    responses:
      200:
        description: Данные комнаты
      404:
        description: Комната не найдена
    """

    room = db.session.get(Room, room_id)
    if not room:
        return jsonify({"error": {"code": "ROOM_NOT_FOUND", "message": "Помещение не найдено"}}), 404
    return jsonify(room.to_dict())


@rooms_bp.patch("/<int:room_id>")
def patch_room(room_id):

    """
    Обновить комнату
    ---
    tags:
      - rooms
    parameters:
      - in: path
        name: room_id
        type: integer
        required: true
      - in: body
        name: body
        schema:
          type: object
          properties:
            status:
              type: string
              enum: [active, maintenance, disabled]
            capacity:
              type: integer
            equipment:
              type: array
              items:
                type: string
            name:
              type: string
    responses:
      200:
        description: Комната обновлена
    """

    room = db.session.get(Room, room_id)
    if not room:
        return jsonify({"error": {"code": "ROOM_NOT_FOUND", "message": "Помещение не найдено"}}), 404

    payload = request.get_json(silent=True) or {}
    if "status" in payload:
        if payload["status"] not in ALLOWED_STATUSES:
            return jsonify({"error": {"code": "INVALID_STATUS",
                                      "message": "Недопустимый статус"}}), 400
        room.status = payload["status"]
    if "capacity" in payload:
        room.capacity = int(payload["capacity"])
    if "equipment" in payload:
        room.equipment = payload["equipment"]
    if "name" in payload:
        room.name = payload["name"]

    db.session.commit()
    return jsonify(room.to_dict())


@rooms_bp.get("/<int:room_id>/reservations")
def room_reservations(room_id):

    """
    Получить резервирования комнаты
    ---
    tags:
      - rooms
    parameters:
      - in: path
        name: room_id
        type: integer
        required: true
    responses:
      200:
        description: Список резервирований
    """

    room = db.session.get(Room, room_id)
    if not room:
        return jsonify({"error": {"code": "ROOM_NOT_FOUND", "message": "Помещение не найдено"}}), 404
    return jsonify([r.to_dict() for r in room.reservations])