"""Pure weekly schedule rules, independent of HTTP and SQLite."""
from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo
from .schema import TABLES

OPEN_HOUR, CLOSE_HOUR = 12, 24
ZONE = "Asia/Yekaterinburg"


class ScheduleInputError(ValueError):
    pass


def validate_interval(start, end):
    if (type(start) is not int or type(end) is not int
            or not OPEN_HOUR <= start < end <= CLOSE_HOUR):
        raise ScheduleInputError("Ожидается целочасовой интервал от 12:00 до 24:00.")


def normalize_hour(value, *, ending=False):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]?[0-9]|2[0-4]):[0-5][0-9]", value):
        raise ScheduleInputError("Неверное время.")
    hour, minute = map(int, value.split(":"))
    if hour < OPEN_HOUR or hour > CLOSE_HOUR or (hour == CLOSE_HOUR and (minute or not ending)):
        raise ScheduleInputError("Время вне часов работы ресторана.")
    return hour


def local_now(now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ScheduleInputError("Необходимо время с часовым поясом.")
    return now.astimezone(ZoneInfo(ZONE))


def relative_weekday(now, offset):
    if type(offset) is not int or offset < 0:
        raise ScheduleInputError("Недопустимый сдвиг дня.")
    return (local_now(now).weekday() + offset) % 7


def ensure_future(now, offset, start):
    relative_weekday(now, offset)
    validate_interval(start, start + 1 if type(start) is int else None)
    local = local_now(now)
    target = datetime.combine(local.date() + timedelta(days=offset),
                              local.time().replace(hour=start, minute=0, second=0, microsecond=0),
                              tzinfo=local.tzinfo)
    if target < local:
        raise ScheduleInputError("Запрошенное время уже прошло.")
    return target.weekday()


def overlaps(start, end, existing_start, existing_end):
    return start < existing_end and end > existing_start


def validate_query(weekday, guests=None, start=None, end=None):
    if type(weekday) is not int or not 0 <= weekday <= 6:
        raise ScheduleInputError("День недели должен быть от 0 до 6.")
    if guests is not None and (type(guests) is not int or guests < 1):
        raise ScheduleInputError("Количество гостей должно быть положительным целым.")
    if start is not None or end is not None:
        validate_interval(start, end)


def make_seed(timestamp):
    # Seven-day deterministic teaching fixture, created only once by migration.
    # 12 + 5*11 + 9 = 76 occupied table-hours; 2/20 extreme durations.
    patterns = ((12,), (4, 4, 3), (3, 4, 4), (5, 3, 3),
                (2, 5, 4), (4, 2, 5), (3, 3, 2, 1))
    result = []
    for day, lengths in enumerate(patterns):
        gap = 12 - sum(lengths)
        cursor = 12 + (gap if day % 2 == 0 else 0)
        for i, length in enumerate(lengths):
            table_id, _, capacity = TABLES[(day + i) % len(TABLES)]
            result.append((table_id, day, cursor, cursor + length,
                           f"Учебная бронь {len(result)+1:02d}", capacity,
                           "active", "seed", None, timestamp, timestamp))
            cursor += length
    return result


def group_day(rows, weekday, guests=None, start=None, end=None):
    validate_query(weekday, guests, start, end)
    tables = {}
    for row in rows:
        t = tables.setdefault(row["table_id"], {
            "table_id": row["table_id"], "number": row["display_number"],
            "capacity": row["capacity"], "busy": [], "available": None})
        if row["start_hour"] is not None:
            t["busy"].append({"start_hour": row["start_hour"], "end_hour": row["end_hour"]})
    eligible = [t for t in tables.values() if guests is None or t["capacity"] >= guests]
    eligible.sort(key=lambda t: t["capacity"])
    if start is not None:
        for t in eligible:
            t["available"] = not any(overlaps(start, end, b["start_hour"], b["end_hour"])
                                     for b in t["busy"])
    selected = next((t["table_id"] for t in eligible if t["available"]), None) if guests is not None and start is not None else None
    return {"weekday": weekday, "open_hour": OPEN_HOUR, "close_hour": CLOSE_HOUR,
            "guests": guests, "start_hour": start, "end_hour": end,
            "tables": eligible, "selected_table_id": selected}
