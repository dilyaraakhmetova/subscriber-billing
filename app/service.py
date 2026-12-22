import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

from .db import database
from .migrations import MAX_MINOR
from .schemas import Operation, OperationPage, OperationType, Subscriber, SubscriberCreate, money


class Billing:
    def __init__(self, path: Path):
        self.path = path

    def create_subscriber(self, data: SubscriberCreate) -> Subscriber:
        with database(self.path, write=True) as connection:
            inserted = connection.execute(
                "INSERT INTO subscribers (phone, name) VALUES (?, ?) ON CONFLICT(phone) DO NOTHING",
                (data.phone, data.name),
            )
            if not inserted.rowcount:
                raise HTTPException(409, "Абонент с таким номером уже существует.")
            return Subscriber(id=inserted.lastrowid, phone=data.phone, name=data.name, balance="0.00")

    def get_subscriber(self, subscriber_id: int) -> Subscriber:
        with database(self.path) as connection:
            return self._subscriber(self._by_id(connection, subscriber_id))

    def find_by_phone(self, phone: str) -> Subscriber:
        with database(self.path) as connection:
            row = connection.execute("SELECT * FROM subscribers WHERE phone = ?", (phone,)).fetchone()
            return self._subscriber(self._require_subscriber(row))

    def apply(
        self,
        subscriber_id: int,
        *,
        kind: OperationType,
        amount_minor: int,
        description: str,
        key: str | None,
    ) -> Operation:
        with database(self.path, write=True) as connection:
            subscriber = self._by_id(connection, subscriber_id)
            if key is not None:
                previous = connection.execute(
                    """
                    SELECT * FROM operations
                    WHERE subscriber_id = ? AND type = ? AND idempotency_key = ?
                    """,
                    (subscriber_id, kind, key),
                ).fetchone()
                if previous is not None:
                    if (previous["amount_minor"], previous["description"]) != (amount_minor, description):
                        raise HTTPException(409, "Этот ключ идемпотентности уже использован с другими данными.")
                    return self._operation(previous)

            delta = amount_minor if kind == "top_up" else -amount_minor
            balance = subscriber["balance_minor"] + delta
            if balance < 0:
                raise HTTPException(409, "Недостаточно средств на балансе.")
            if balance > MAX_MINOR:
                raise HTTPException(409, "Пополнение превышает максимальный баланс.")

            created_at = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            connection.execute("UPDATE subscribers SET balance_minor = ? WHERE id = ?", (balance, subscriber_id))
            inserted = connection.execute(
                """
                INSERT INTO operations (
                    subscriber_id, type, amount_minor, description, created_at,
                    balance_after_minor, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (subscriber_id, kind, amount_minor, description, created_at, balance, key),
            )
            return Operation(
                id=inserted.lastrowid, type=kind, amount=money(amount_minor),
                description=description, created_at=created_at, balance_after=money(balance),
            )

    def history(self, subscriber_id: int, limit: int, before_id: int | None) -> OperationPage:
        with database(self.path) as connection:
            self._by_id(connection, subscriber_id)
            if before_id is None:
                rows = connection.execute(
                    "SELECT * FROM operations WHERE subscriber_id = ? ORDER BY id DESC LIMIT ?",
                    (subscriber_id, limit + 1),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM operations WHERE subscriber_id = ? AND id < ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (subscriber_id, before_id, limit + 1),
                ).fetchall()
            return OperationPage(
                items=[self._operation(row) for row in rows[:limit]],
                next_cursor=rows[limit - 1]["id"] if len(rows) > limit else None,
            )

    @staticmethod
    def _require_subscriber(row: sqlite3.Row | None) -> sqlite3.Row:
        if row is None:
            raise HTTPException(404, "Абонент не найден.")
        return row

    def _by_id(self, connection: sqlite3.Connection, subscriber_id: int) -> sqlite3.Row:
        row = connection.execute("SELECT * FROM subscribers WHERE id = ?", (subscriber_id,)).fetchone()
        return self._require_subscriber(row)

    @staticmethod
    def _subscriber(row: sqlite3.Row) -> Subscriber:
        return Subscriber(id=row["id"], phone=row["phone"], name=row["name"], balance=money(row["balance_minor"]))

    @staticmethod
    def _operation(row: sqlite3.Row) -> Operation:
        return Operation(
            id=row["id"], type=row["type"], amount=money(row["amount_minor"]),
            description=row["description"], created_at=row["created_at"],
            balance_after=money(row["balance_after_minor"]),
        )
