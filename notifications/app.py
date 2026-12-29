from flask import Flask, jsonify
from flask_cors import CORS

from config import Config
from extensions import db
from flasgger import Swagger


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or Config)

    db.init_app(app)

    # Разрешаем Cross-Origin запросы (CORS)
    CORS(app)

    # --- Swagger ---
    Swagger(app, template={
        "info": {
            "title": "Notifications Service API",
            "description": "Учебный сервис управления переговорными комнатами",
            "version": "1.0.0"
        }
    })

    from routes.health import health_bp
    from routes.events import events_bp
    from routes.notifications import notifications_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(notifications_bp)

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Ресурс не найден"}}), 404

    # Ожидание готовности БД и создание таблиц
    import time
    from sqlalchemy.exc import OperationalError

    with app.app_context():
        for i in range(10):
            try:
                db.create_all()
                break
            except OperationalError:
                print(f"База данных еще не готова, попытка {i+1}/10...")
                time.sleep(2)
        else:
            raise Exception("Не удалось подключиться к базе данных")

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=5000)