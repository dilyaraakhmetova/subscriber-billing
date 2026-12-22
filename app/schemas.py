import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from .migrations import MAX_MINOR

MONEY_PATTERN = r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?"


def minor_units(amount: str) -> int:
    rubles, _, kopecks = amount.partition(".")
    return int(rubles) * 100 + int(kopecks.ljust(2, "0"))


def money(amount_minor: int) -> str:
    rubles, kopecks = divmod(amount_minor, 100)
    return f"{rubles}.{kopecks:02d}"


def positive_amount(value: str) -> str:
    if not re.fullmatch(MONEY_PATTERN, value) or not 0 < minor_units(value) <= MAX_MINOR:
        raise ValueError("Введите положительную сумму в рублях, до двух знаков после точки.")
    return value


def normalize_phone(value: str) -> str:
    digits = re.sub(r"[ ()-]", "", value)
    if not re.fullmatch(r"\+?[1-9][0-9]{7,14}", digits):
        raise ValueError("Введите телефон с кодом страны, от 8 до 15 цифр.")
    return "+" + digits.lstrip("+")


Phone = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40), AfterValidator(normalize_phone)]
Amount = Annotated[str, AfterValidator(positive_amount)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
OperationType = Literal["top_up", "charge"]


class SubscriberCreate(BaseModel):
    phone: Phone
    name: Name


class Subscriber(BaseModel):
    id: int
    phone: str
    name: str
    balance: str


class TopUp(BaseModel):
    amount: Amount = Field(examples=["125.50"], description="Положительная десятичная строка в рублях.")


class Charge(TopUp):
    description: Description


class Operation(BaseModel):
    id: int
    type: OperationType
    amount: str
    description: str
    created_at: str
    balance_after: str


class OperationPage(BaseModel):
    items: list[Operation]
    next_cursor: int | None


class ValidationIssue(BaseModel):
    field: str
    message: str


class ValidationProblem(BaseModel):
    detail: str
    errors: list[ValidationIssue]
