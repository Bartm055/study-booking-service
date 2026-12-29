from flask import Blueprint, jsonify

public_bp = Blueprint("public", __name__)


@public_bp.get("/")
def index():
    return jsonify({"service": "rooms", "docs": "/api/v1/rooms"})