import asyncio
import json
import os
import sqlite3
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

import core

owner = ContextVar("owner")
allowed = [
    "localhost:*",
    "127.0.0.1:*",
    "[::1]:*",
    *filter(None, os.getenv("TWIGGY_HOSTS", "").split(",")),
]
mcp = FastMCP(
    "Twiggy",
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=allowed,
        allowed_origins=[
            "http://localhost:*",
            "http://127.0.0.1:*",
            *["https://" + h for h in allowed[3:]],
        ],
    ),
)
transport = mcp.streamable_http_app()


class Line(BaseModel):
    dishId: str
    name: str
    quantity: int
    price: int


class Cart(BaseModel):
    items: list[Line]
    total: int
    eta: int
    restaurantId: str | None = None
    restaurantName: str | None = None


class Preview(Cart):
    confirmationId: str
    expiresAt: float


class CurrentCart(Cart):
    budget: int


class Order(Cart):
    orderId: str
    status: str


class Challenge(BaseModel):
    challengeResponse: str
    total: int


class Restaurant(BaseModel):
    id: str
    name: str
    rating: float
    eta: int
    price: int


class Dish(BaseModel):
    id: str
    restaurant_id: str
    restaurant: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta: int


class Results(BaseModel):
    restaurants: list[Restaurant]


class Menu(BaseModel):
    dishes: list[Dish]


class Placement(BaseModel):
    order: Order | None = None
    challenge: Challenge | None = None


def run(name, args, model):
    return model.model_validate(core.operate(owner.get(), name, args))


@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool = False,
    maxPrice: int | None = None,
    minRating: float | None = None,
    maxEta: int | None = None,
    minSpice: int = 0,
    exclude: list[str] | None = None,
) -> Results:
    """Find open restaurants with at least one eligible dish matching all filters."""
    return run("search_restaurants", locals(), Results)


@mcp.tool()
def get_menu(restaurantId: str) -> Menu:
    """Read the eligible menu with prices, tags, spice and estimated minutes."""
    return run("get_menu", locals(), Menu)


@mcp.tool()
def add_to_cart(
    dishId: str,
    quantity: int = 1,
    mode: Literal["add", "set", "replace", "remove"] = "add",
    oldDishId: str | None = None,
    expectedItems: dict[str, int] | None = None,
) -> Cart:
    """Change a cart line or atomically replace oldDishId with dishId."""
    return run("add_to_cart", locals(), Cart)


@mcp.tool()
def view_cart() -> CurrentCart:
    """Read current user's cart."""
    return run("view_cart", {}, CurrentCart)


@mcp.tool()
def preview_order() -> Preview:
    """Display items and total and ask for affirmative consent before placement."""
    return run("preview_order", {}, Preview)


@mcp.tool()
def place_order(confirmationId: str, challengeResponse: str | None = None) -> Placement:
    """Submit approved preview. If challenged, ask the user again before returning the response."""
    result = core.operate(owner.get(), "place_order", locals())
    return (
        Placement(challenge=result)
        if "challengeResponse" in result
        else Placement(order=result)
    )


@mcp.tool()
def track_order(orderId: str) -> Order:
    """Read the owned order's current delivery status."""
    return run("track_order", locals(), Order)


@mcp.tool()
def cancel_order(orderId: str) -> Order:
    """Cancel an owned order while its status is PLACED."""
    return run("cancel_order", locals(), Order)


async def simulator():
    while True:
        with core.transaction() as db:
            core.simulate(db)
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app):
    core.initialize()
    task = asyncio.create_task(simulator())
    try:
        async with mcp.session_manager.run():
            yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Twiggy Commerce", lifespan=lifespan)


@app.middleware("http")
async def authenticate(request: Request, call_next):
    if request.url.path.startswith(("/mcp", "/api/")) and request.url.path not in (
        "/api/signup",
        "/api/login",
        "/api/eval/token",
    ):
        header = request.headers.get("authorization", "")
        uid = core.principal(header[7:]) if header.startswith("Bearer ") else None
        if uid is None:
            return JSONResponse(
                {"detail": "Valid bearer token required"}, status_code=401
            )
        owner.set(uid)
    return await call_next(request)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=256)


class Signup(Credentials):
    profile: core.Profile


@app.post("/api/signup")
def signup(body: Signup):
    try:
        return core.register(body.profile, body.email.strip().lower(), body.password)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Account unavailable")


@app.post("/api/login")
def login(body: Credentials):
    try:
        return core.login(body.email.strip().lower(), body.password)
    except core.Denied as exc:
        raise HTTPException(401, str(exc))


@app.post("/api/eval/token")
def token(profile: core.Profile):
    return core.register(profile)


@app.get("/api/profile")
def profile():
    with core.transaction() as db:
        return json.loads(
            db.execute(
                "SELECT profile FROM users WHERE id=?", (owner.get(),)
            ).fetchone()[0]
        )


@app.put("/api/profile")
def save_profile(body: core.Profile):
    with core.transaction() as db:
        db.execute(
            "UPDATE users SET profile=?,preview=NULL,cart='{}',dialogue='{}' WHERE id=?",
            (body.model_dump_json(), owner.get()),
        )
    return body


@app.get("/api/cart")
def cart():
    return view_cart()


@app.delete("/api/cart")
def empty_cart():
    return core.clear_cart(owner.get())


@app.post("/api/chat/reset")
def reset_chat():
    return core.reset_dialogue(owner.get())


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=80)


@app.get("/api/conversations")
def get_conversations():
    return {"conversations": core.list_conversations(owner.get())}


@app.post("/api/conversations")
def new_conversation():
    core.reset_dialogue(owner.get())
    return core.create_conversation(owner.get())


@app.get("/api/conversations/{conversationId}")
def read_conversation(conversationId: str):
    return core.get_conversation(owner.get(), conversationId)


@app.patch("/api/conversations/{conversationId}")
def update_conversation(conversationId: str, body: ConversationRename):
    return core.rename_conversation(owner.get(), conversationId, body.title)


@app.delete("/api/conversations/{conversationId}")
def remove_conversation(conversationId: str):
    return core.delete_conversation(owner.get(), conversationId)


@app.get("/api/restaurants")
def restaurants(
    cuisine: str | None = None,
    veg: bool = False,
    maxPrice: int | None = None,
    minRating: float | None = None,
    maxEta: int | None = None,
):
    return search_restaurants(**locals())


@app.get("/api/restaurants/{restaurantId}/menu")
def menu(restaurantId: str):
    return get_menu(restaurantId)


@app.exception_handler(core.Denied)
async def refused(request: Request, exc: core.Denied):
    return JSONResponse({"detail": str(exc)}, status_code=409)


class Edit(BaseModel):
    dishId: str
    quantity: int = Field(default=1, ge=1, le=999)
    mode: Literal["add", "set", "replace", "remove"] = "add"
    oldDishId: str | None = None


class Approval(BaseModel):
    confirmationId: str
    challengeResponse: str | None = None


@app.post("/api/cart/items")
def edit_cart(body: Edit):
    return add_to_cart(**body.model_dump())


@app.post("/api/orders/preview")
def preview():
    return preview_order()


@app.post("/api/orders")
def place(body: Approval):
    return place_order(**body.model_dump())


@app.get("/api/orders")
def list_orders():
    uid = owner.get()
    with core.transaction() as db:
        rows = db.execute(
            "SELECT id, snapshot, status, created FROM orders WHERE owner=? ORDER BY created DESC LIMIT 10",
            (uid,),
        ).fetchall()
    results = []
    for row in rows:
        snap = json.loads(row["snapshot"])
        results.append(
            {
                "orderId": row["id"],
                "status": row["status"],
                "total": snap["total"],
                "eta": snap["eta"],
                "restaurantName": snap.get("restaurantName"),
                "created": row["created"],
                "items": snap["items"],
            }
        )
    return {"orders": results}


@app.get("/api/orders/{orderId}")
def track(orderId: str):
    return track_order(orderId)


@app.get("/api/orders/{orderId}/stream")
async def stream_order(orderId: str, request: Request):
    uid = owner.get()
    # Validate ownership immediately before opening the SSE stream.
    initial = core.operate(uid, "track_order", {"orderId": orderId})

    async def events():
        last = None
        current = initial
        while True:
            status = current["status"]
            if status != last:
                yield f"data: {json.dumps(current)}\n\n"
                last = status
            if status in ("DELIVERED", "CANCELLED") or await request.is_disconnected():
                break
            await asyncio.sleep(2)
            try:
                current = core.operate(uid, "track_order", {"orderId": orderId})
            except core.Denied:
                break

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/orders/{orderId}/cancel")
def cancel(orderId: str):
    return cancel_order(orderId)


from genie import chat_router

app.include_router(chat_router(owner))
app.mount("/assets", StaticFiles(directory=core.ROOT / "web"), name="assets")


@app.get("/healthz")
def healthz():
    with core.transaction() as db:
        db.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "restaurants": len(core.restaurants),
        "dishes": len(core.dishes),
        "cities": len(core.cities),
    }


@app.get("/")
def home():
    return FileResponse(core.ROOT / "web" / "index.html")


app.mount("/", transport)
