from datetime import datetime, timezone

from extensions import db


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.String(64), unique=True, nullable=False)
    event_type = db.Column(db.String(64), nullable=False)
    booking_id = db.Column(db.Integer, nullable=False, index=True)
    room_id = db.Column(db.Integer, nullable=False)
    message = db.Column(db.String(512), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True),
                           default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "booking_id": self.booking_id,
            "room_id": self.room_id,
            "message": self.message,
            "created_at": self.created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        }