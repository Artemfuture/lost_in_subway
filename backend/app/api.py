import hashlib
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from . import auth, service
from .config import settings
from .db import get_db
from .models import FoundItem, LoginSession, LostRequest, Station, User
from .schemas import (
    CandidateAction,
    Clarification,
    ItemCreate,
    Login,
    RequestCreate,
    RequestEdit,
    Version,
)


def browser_marker(
    x_app_client: str = Header(
        default="passenger",
        description="CSRF-маркер клиента: passenger или staff. Права определяются серверной сессией, а не этим заголовком.",
    ),
):
    return x_app_client


app = FastAPI(
    title="Поиск вещей в метро — демостенд",
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    dependencies=[Depends(browser_marker)],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if request.headers.get("X-App-Client") not in {"passenger", "staff"} or (
            origin and origin not in settings().allowed_origins
        ):
            return JSONResponse(
                {"detail": "Запрос отклонён. Откройте приложение и повторите действие."},
                status_code=403,
            )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        {
            "detail": "Проверьте заполнение полей",
            "errors": [
                {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
                for e in exc.errors()
            ],
        },
        status_code=422,
    )


@app.get("/api/health")
def health(db=Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "synthetic": True}


@app.post("/api/auth/{portal}/login")
def login(
    portal: Literal["passenger", "staff"], payload: Login, response: Response, db=Depends(get_db)
):
    return auth.login(db, payload.username, payload.password, portal, response)


@app.get("/api/auth/{portal}/me")
def me(portal: Literal["passenger", "staff"], request: Request, db=Depends(get_db)):
    return auth.user_view(auth.authenticated(request, db, portal))


@app.post("/api/auth/{portal}/logout")
def logout(
    portal: Literal["passenger", "staff"], request: Request, response: Response, db=Depends(get_db)
):
    token = request.cookies.get(portal + "_session", "")
    session = db.get(LoginSession, hashlib.sha256(token.encode()).hexdigest())
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie(portal + "_session", path="/api")
    return {"ok": True}


@app.get("/api/stations")
def stations(db=Depends(get_db)):
    return [
        {
            "id": s.id,
            "name": s.name,
            "line_id": s.line_id,
            "line_name": s.line_name,
            "line_color": s.line_color,
            "order": s.order,
            "terminal": s.terminal,
        }
        for s in db.scalars(select(Station).order_by(Station.line_name, Station.order))
    ]


@app.post("/api/requests", status_code=201)
def create_request(
    payload: RequestCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None),
    user=Depends(auth.passenger),
    db=Depends(get_db),
):
    req, created = service.create_request(db, user, payload.model_dump(), idempotency_key)
    response.status_code = 201 if created else 200
    return service.request_view(db, req)


@app.get("/api/requests")
def requests(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(auth.passenger),
    db=Depends(get_db),
):
    query = select(LostRequest).where(LostRequest.owner_id == user.id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(LostRequest.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {
        "items": [service.request_view(db, r) for r in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@app.get("/api/requests/{rid}")
def request_detail(rid: UUID, user=Depends(auth.passenger), db=Depends(get_db)):
    return service.request_view(db, service.owned_request(db, rid, user))


@app.patch("/api/requests/{rid}")
def edit_request(rid: UUID, payload: RequestEdit, user=Depends(auth.passenger), db=Depends(get_db)):
    req = service.owned_request(db, rid, user, lock=True)
    return service.request_view(db, service.edit_request(db, req, user, payload.model_dump()))


@app.post("/api/requests/{rid}/cancel")
def cancel_request(rid: UUID, payload: Version, user=Depends(auth.passenger), db=Depends(get_db)):
    req = service.owned_request(db, rid, user, lock=True)
    return service.request_view(db, service.cancel_request(db, req, user, payload.version))


@app.get("/api/staff/requests")
def staff_requests(
    q: str = Query("", max_length=120),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(auth.staff),
    db=Depends(get_db),
):
    query = (
        select(LostRequest)
        .join(User, User.id == LostRequest.owner_id)
        .where(User.department == user.department)
    )
    if q:
        query = query.where(LostRequest.description.icontains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(LostRequest.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {
        "items": [service.request_view(db, r, staff=True) for r in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@app.get("/api/staff/requests/{rid}")
def staff_detail(rid: UUID, user=Depends(auth.staff), db=Depends(get_db)):
    return service.staff_detail(db, service.staff_request(db, rid, user), user)


@app.get("/api/staff/items")
def staff_items(
    q: str = Query("", max_length=120),
    status: Literal["available", "reserved", "issued"] | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(auth.staff),
    db=Depends(get_db),
):
    query = select(FoundItem).where(FoundItem.department == user.department)
    if q:
        query = query.where(
            FoundItem.description.icontains(q, autoescape=True)
            | FoundItem.code.icontains(q, autoescape=True)
        )
    if status:
        query = query.where(FoundItem.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(FoundItem.registered_at.desc()).limit(limit).offset(offset)
    ).all()
    return {
        "items": [service.item_view(db, r) for r in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@app.post("/api/staff/items", status_code=201)
def create_item(
    payload: ItemCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None),
    user=Depends(auth.staff),
    db=Depends(get_db),
):
    item, created = service.create_item(db, user, payload.model_dump(), idempotency_key)
    response.status_code = 201 if created else 200
    return service.item_view(db, item)


@app.post("/api/staff/candidates/{cid}/actions")
def candidate_action(
    cid: UUID, payload: CandidateAction, user=Depends(auth.staff), db=Depends(get_db)
):
    req = service.act_candidate(db, user, cid, payload.action, payload.note)
    return service.staff_detail(db, req, user)


@app.post("/api/staff/requests/{rid}/clarifications")
def clarification(rid: UUID, payload: Clarification, user=Depends(auth.staff), db=Depends(get_db)):
    req = service.staff_request(db, rid, user, lock=True)
    if req.status == "closed":
        service.fail("Обращение закрыто")
    req.status = "needs_verification"
    service.history(db, req, "clarification", payload.message, user)
    service.audit(db, user, "clarification_requested", req.id)
    db.commit()
    return service.staff_detail(db, req, user)
