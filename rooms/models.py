from datetime import datetime, timezone

from extensions import db


class Room(db.Model):
    __tablename__ = "rooms"

    id = db.Column(db.Integer, primary_key=True)
    room_code = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    location_code = db.Column(db.String(64), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    equipment = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(32), nullable=False, default="active")

    reservations = db.relationship("Reservation", backref="room", lazy="select")

    def to_dict(self):
        return {
            "id": self.id,
            "room_code": self.room_code,
            "name": self.name,
            "location_code": self.location_code,
            "capacity": self.capacity,
            "equipment": self.equipment or [],
            "status": self.status,
        }


class Reservation(db.Model):
    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id"), nullable=False)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=False)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=False)
    attendees_count = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), nullable=False, default="active")

    __table_args__ = (
        db.UniqueConstraint("booking_id", name="uq_reservation_booking_id"),
        db.Index("ix_reservation_room_time", "room_id", "starts_at", "ends_at"),
    )

    def to_dict(self):
        return {
            "reservation_id": self.id,
            "booking_id": self.booking_id,
            "room_id": self.room_id,
            "starts_at": self.starts_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "ends_at": self.ends_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "status": self.status,
        }