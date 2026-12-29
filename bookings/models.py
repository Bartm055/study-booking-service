from datetime import datetime, timezone

from extensions import db


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    booking_reference = db.Column(db.String(64), unique=True, nullable=False)
    organizer_reference = db.Column(db.String(64), nullable=False, index=True)
    room_id = db.Column(db.Integer, nullable=False)
    room_name_snapshot = db.Column(db.String(255), nullable=True)
    room_capacity_snapshot = db.Column(db.Integer, nullable=True)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=False)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=False)
    attendees_count = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), nullable=False, default="pending")
    reservation_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True),
                           default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "booking_reference": self.booking_reference,
            "organizer_reference": self.organizer_reference,
            "room_id": self.room_id,
            "room_name_snapshot": self.room_name_snapshot,
            "starts_at": self.starts_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "ends_at": self.ends_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "attendees_count": self.attendees_count,
            "status": self.status,
        }