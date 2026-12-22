from pathlib import Path

from fastapi import HTTPException

from .db import migrate
from .schemas import SubscriberCreate, minor_units
from .service import Billing

DEMO_PHONE = "+79990000001"


def seed_demo(path: Path) -> int:
    migrate(path)
    billing = Billing(path)
    try:
        subscriber = billing.find_by_phone(DEMO_PHONE)
    except HTTPException as error:
        if error.status_code != 404:
            raise
        subscriber = billing.create_subscriber(SubscriberCreate(phone=DEMO_PHONE, name="Анна Смирнова"))

    samples = (
        ("top_up", "1500.00", "Пополнение баланса"),
        ("charge", "490.00", "Абонентская плата"),
        ("charge", "99.00", "Пакет SMS"),
        ("top_up", "800.00", "Пополнение баланса"),
        ("charge", "149.00", "Дополнительный пакет интернета"),
        ("charge", "112.00", "Междугородние звонки"),
        ("top_up", "1000.00", "Пополнение баланса"),
    )
    for index, (kind, amount, description) in enumerate(samples, start=1):
        billing.apply(
            subscriber.id, kind=kind, amount_minor=minor_units(amount),
            description=description, key=f"demo-v1-{index}",
        )
    return subscriber.id
