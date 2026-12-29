from flask import Blueprint, jsonify

from models import Notification

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/v1")


@notifications_bp.get("/bookings/<int:booking_id>/notifications")
def by_booking(booking_id):

    """
    Получить уведомления по бронированию
    ---
    tags:
      - notifications
    parameters:
      - in: path
        name: booking_id
        type: integer
        required: true
        example: 1
    responses:
      200:
        description: Список уведомлений
    """

    notes = (Notification.query
             .filter_by(booking_id=booking_id)
             .order_by(Notification.id)
             .all())
    return jsonify([n.to_dict() for n in notes])