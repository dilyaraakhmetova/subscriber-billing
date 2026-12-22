from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Path as PathParam, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT, database_path
from .db import migrate
from .schemas import Charge, Operation, OperationPage, Phone, Subscriber, SubscriberCreate, TopUp, ValidationProblem, minor_units
from .service import Billing

MAX_ID = 2**63 - 1
SubscriberId = Annotated[int, PathParam(ge=1, le=MAX_ID)]
KeyHeader = Header(alias="Idempotency-Key", max_length=128, pattern=r"^[!-~]+$")
IdempotencyKey = Annotated[str, KeyHeader]
OptionalKey = Annotated[str | None, KeyHeader]


def create_app(db_path: Path | None = None) -> FastAPI:
    path = db_path if db_path is not None else database_path()
    billing = Billing(path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        migrate(path)
        yield

    api = FastAPI(
        title="Сервис баланса абонента",
        version="1.0.0",
        lifespan=lifespan,
        responses={422: {"model": ValidationProblem, "description": "Некорректный запрос"}},
    )

    @api.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        field_messages = {
            "amount": "Введите положительную сумму в рублях строкой, например «125.50», с точностью до копеек.",
            "phone": "Введите телефон с кодом страны, от 8 до 15 цифр.",
            "name": "Введите имя длиной от 1 до 100 символов.",
            "description": "Введите описание длиной от 1 до 250 символов.",
            "idempotency-key": "Передайте Idempotency-Key: от 1 до 128 печатных ASCII-символов без пробелов.",
            "subscriber_id": "ID абонента должен быть положительным целым числом в допустимом диапазоне.",
            "before_id": "Курсор before_id должен быть положительным целым числом.",
            "limit": "Размер страницы limit должен быть целым числом от 1 до 100.",
        }
        details = [
            {"field": str(item["loc"][-1]).lower() if item["loc"] else "request", "message": item["msg"]}
            for item in error.errors()
        ]
        message = field_messages.get(details[0]["field"], "Проверьте формат и обязательные поля запроса.")
        return JSONResponse(status_code=422, content={"detail": message, "errors": details})

    @api.post("/subscribers", response_model=Subscriber, status_code=201, summary="Создать абонента")
    def create_subscriber(body: SubscriberCreate) -> Subscriber:
        return billing.create_subscriber(body)

    @api.get("/subscribers", response_model=Subscriber, summary="Найти абонента по телефону")
    def find_subscriber(phone: Annotated[Phone, Query()]) -> Subscriber:
        return billing.find_by_phone(phone)

    @api.get("/subscribers/{subscriber_id}", response_model=Subscriber, summary="Получить баланс")
    def get_subscriber(subscriber_id: SubscriberId) -> Subscriber:
        return billing.get_subscriber(subscriber_id)

    @api.post("/subscribers/{subscriber_id}/top-up", response_model=Operation, summary="Пополнить баланс")
    def top_up(subscriber_id: SubscriberId, body: TopUp, key: IdempotencyKey) -> Operation:
        return billing.apply(
            subscriber_id, kind="top_up", amount_minor=minor_units(body.amount),
            description="Пополнение баланса", key=key,
        )

    @api.post("/subscribers/{subscriber_id}/charge", response_model=Operation, summary="Списать с баланса")
    def charge(subscriber_id: SubscriberId, body: Charge, key: OptionalKey = None) -> Operation:
        return billing.apply(
            subscriber_id, kind="charge", amount_minor=minor_units(body.amount),
            description=body.description, key=key,
        )

    @api.get("/subscribers/{subscriber_id}/operations", response_model=OperationPage, summary="Показать историю")
    def history(
        subscriber_id: SubscriberId,
        limit: Annotated[int, Query(ge=1, le=100)] = 10,
        before_id: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    ) -> OperationPage:
        return billing.history(subscriber_id, limit, before_id)

    frontend = ROOT / "frontend" / "dist"
    if (frontend / "assets").is_dir():
        api.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

    @api.get("/", include_in_schema=False)
    def operator_page() -> FileResponse:
        index = frontend / "index.html"
        if not index.is_file():
            raise HTTPException(503, "Сначала соберите интерфейс командой ./start.command.")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return api


app = create_app()
