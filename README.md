# Учебная микросервисная система бронирования переговорных комнат

## Назначение сервисов

| Сервис | Ответственность | Собственная БД |
|--------|-----------------|----------------|
| **Rooms** | Помещения, вместимость, оборудование, статусы, атомарное резервирование интервалов, предотвращение пересечений | `rooms-db` (PostgreSQL) |
| **Bookings** | Заявки пользователей, жизненный цикл бронирования, снимок помещения, оркестрация | `bookings-db` (PostgreSQL) |
| **Notifications** | Регистрация учебных уведомлений по событиям подтверждения/отмены | `notifications-db` (PostgreSQL) |

## Схема взаимодействия
Клиент
│
├──→ Bookings ──→ Rooms: резервирование / освобождение / проверка
│ └────→ Notifications: события BookingConfirmed / BookingCancelled
│
├──→ Rooms (публичный API: список помещений, резервирования)
└──→ Notifications (публичный API: список уведомлений по booking_id)

## Жизненный цикл бронирования
pending → confirmed → cancelled
│ │
│ └→ cancellation_pending → cancelled
├→ rejected
└→ confirmation_unknown → (re-check) → confirmed / rejected

## Правила пересечения интервалов

Интервал бронирования — полуоткрытый: `[starts_at, ends_at)`.

Две брони пересекаются, если:
new_start < existing_end AND new_end > existing_start

Дополнительные правила:
- `starts_at < ends_at`;
- начало в будущем (UTC);
- максимальная длительность — 8 часов;
- `attendees_count <= capacity`;
- освобождённые резервирования не участвуют в проверке;
- все времена — с часовым поясом, хранятся в UTC.

## Запуск

```bash
cp .env.example .env
docker compose up --build
Сервисы:

Rooms: http://localhost:5001

Bookings: http://localhost:5002

Notifications: http://localhost:5003
