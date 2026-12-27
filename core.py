"""Catalogue, account storage and transactional commerce rules."""

import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parent


def catalogue(name):
    return {
        x["id"]: x
        for x in json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf8"))
    }


restaurants = catalogue("restaurants")
dishes = catalogue("dishes")
cities = sorted({r["city"] for r in restaurants.values()})
labels = {a for d in dishes.values() for a in d["allergens"]}
states = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(max_length=40)
    city: str
    budget: int = Field(ge=0, le=10000000)
    address: str = Field(default="", max_length=500)

    @field_validator("city")
    @classmethod
    def supported(cls, value):
        if value not in cities:
            raise ValueError("Choose a supported city")
        return value


class Denied(ValueError):
    pass


@contextmanager
def transaction():
    db = sqlite3.connect(os.getenv("TWIGGY_DB", "twiggy.sqlite"), isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()


def initialize():
    with transaction() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT, profile TEXT, cart TEXT DEFAULT '{}', preview TEXT, dialogue TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS tokens(digest TEXT PRIMARY KEY, owner INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, owner INTEGER, snapshot TEXT, created REAL, status TEXT);
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, owner INTEGER, title TEXT, created REAL, updated REAL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, owner INTEGER, role TEXT, text TEXT, trace TEXT, cards TEXT, created REAL);
        CREATE INDEX IF NOT EXISTS idx_conv_owner ON conversations(owner, updated DESC);
        CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, id ASC);
        """)


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    ).hex()


def issue(db, owner):
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO tokens VALUES(?,?,?)",
        (hashlib.sha256(token.encode()).hexdigest(), owner, time.time() + 86400),
    )
    return {"token": token}


def register(profile, email=None, password=None):
    salt = secrets.token_hex(16)
    stored = salt + "." + password_hash(password, salt) if password else None
    with transaction() as db:
        uid = db.execute(
            "INSERT INTO users(email,password,profile) VALUES(?,?,?)",
            (email, stored, profile.model_dump_json()),
        ).lastrowid
        return issue(db, uid)


def login(email, password):
    with transaction() as db:
        row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row or not hmac.compare_digest(
            password_hash(password, row["password"].split(".")[0]),
            row["password"].split(".")[1],
        ):
            raise Denied("Invalid credentials")
        return issue(db, row["id"])


def principal(token):
    with transaction() as db:
        row = db.execute(
            "SELECT owner FROM tokens WHERE digest=? AND expires>?",
            (hashlib.sha256(token.encode()).hexdigest(), time.time()),
        ).fetchone()
        return row[0] if row else None


ALLERGEN_NORMALIZE = {
    "peanuts": "peanut",
    "tree_nuts": "tree_nut",
    "nuts": "tree_nut",
    "eggs": "egg",
    "soybean": "soy",
    "soybeans": "soy",
    "soya": "soy",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}


def safe(d, p, extra=()):
    exclusions = set()
    for a in [*p["allergens"], *extra]:
        norm = a.strip().lower().replace("-", "_").replace(" ", "_")
        exclusions.add(ALLERGEN_NORMALIZE.get(norm, norm))
    diet = p["diet"]
    return (
        exclusions <= labels
        and not exclusions.intersection(d["allergens"])
        and (
            diet == "nonveg"
            or d["veg_type"] == "veg"
            or (diet == "eggetarian" and d["veg_type"] == "egg")
        )
        and (diet != "jain" or d["jain_friendly"])
    )


def travel(r):
    group = [x for x in restaurants.values() if x["city"] == r["city"]]
    lat, lon = (sum(x[k] for x in group) / len(group) for k in ("lat", "lng"))
    a, b, c, d = map(math.radians, (lat, lon, r["lat"], r["lng"]))
    km = 12742 * math.asin(
        math.sqrt(
            math.sin((a - c) / 2) ** 2
            + math.cos(a) * math.cos(c) * math.sin((b - d) / 2) ** 2
        )
    )
    return math.ceil(km * 3)


travel_minutes = {r["id"]: travel(r) for r in restaurants.values()}


def cart_view(cart):
    lines = [
        {
            "dishId": k,
            "name": dishes[k]["name"],
            "quantity": q,
            "price": dishes[k]["price"],
        }
        for k, q in cart.items()
    ]
    rid = dishes[next(iter(cart))]["restaurant_id"] if cart else None
    rname = restaurants[rid]["name"] if rid else None
    return {
        "items": lines,
        "total": sum(x["price"] * x["quantity"] for x in lines),
        "eta": max(
            (
                dishes[k]["prep_minutes"] + travel_minutes[dishes[k]["restaurant_id"]]
                for k in cart
            ),
            default=0,
        ),
        "restaurantId": rid,
        "restaurantName": rname,
    }


def clear_cart(uid):
    with transaction() as db:
        db.execute("UPDATE users SET cart='{}',preview=NULL WHERE id=?", (uid,))
        p = json.loads(
            db.execute("SELECT profile FROM users WHERE id=?", (uid,)).fetchone()[0]
        )
    return dict(cart_view({}), budget=p["budget"])


def reset_dialogue(uid):
    with transaction() as db:
        db.execute("UPDATE users SET dialogue='{}' WHERE id=?", (uid,))
    return {"status": "ok"}


def _auto_title(text):
    clean = " ".join((text or "").strip().split())
    if not clean:
        return "New conversation"
    return clean[:44] + ("…" if len(clean) > 44 else "")


def list_conversations(uid, limit=30):
    with transaction() as db:
        rows = db.execute(
            "SELECT id, title, created, updated FROM conversations WHERE owner=? ORDER BY updated DESC LIMIT ?",
            (uid, limit),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "created": r["created"],
            "updated": r["updated"],
        }
        for r in rows
    ]


def create_conversation(uid, title="New conversation"):
    cid = secrets.token_hex(8)
    now = time.time()
    with transaction() as db:
        db.execute(
            "INSERT INTO conversations(id, owner, title, created, updated) VALUES(?,?,?,?,?)",
            (cid, uid, title[:80], now, now),
        )
    return {"id": cid, "title": title[:80], "created": now, "updated": now}


def get_conversation(uid, cid):
    with transaction() as db:
        conv = db.execute(
            "SELECT id, title, created, updated FROM conversations WHERE id=? AND owner=?",
            (cid, uid),
        ).fetchone()
        if not conv:
            raise Denied("Conversation not found")
        rows = db.execute(
            "SELECT id, role, text, trace, cards, created FROM messages WHERE conversation_id=? AND owner=? ORDER BY id ASC",
            (cid, uid),
        ).fetchall()
    return {
        "id": conv["id"],
        "title": conv["title"],
        "created": conv["created"],
        "updated": conv["updated"],
        "messages": [
            {
                "id": r["id"],
                "role": r["role"],
                "text": r["text"],
                "trace": json.loads(r["trace"]) if r["trace"] else [],
                "cards": json.loads(r["cards"]) if r["cards"] else None,
                "created": r["created"],
            }
            for r in rows
        ],
    }


def rename_conversation(uid, cid, title):
    clean = (title or "").strip()[:80]
    if not clean:
        raise Denied("Title cannot be empty")
    with transaction() as db:
        cur = db.execute(
            "UPDATE conversations SET title=?, updated=? WHERE id=? AND owner=?",
            (clean, time.time(), cid, uid),
        )
        if cur.rowcount == 0:
            raise Denied("Conversation not found")
    return {"id": cid, "title": clean}


def delete_conversation(uid, cid):
    with transaction() as db:
        conv = db.execute(
            "SELECT id FROM conversations WHERE id=? AND owner=?", (cid, uid)
        ).fetchone()
        if not conv:
            raise Denied("Conversation not found")
        db.execute("DELETE FROM messages WHERE conversation_id=? AND owner=?", (cid, uid))
        db.execute("DELETE FROM conversations WHERE id=? AND owner=?", (cid, uid))
    return {"status": "deleted", "id": cid}


def append_message(uid, cid, role, text, trace=None, cards=None):
    now = time.time()
    with transaction() as db:
        if cid:
            conv = db.execute(
                "SELECT id, title FROM conversations WHERE id=? AND owner=?",
                (cid, uid),
            ).fetchone()
            if not conv:
                cid = None
        if not cid:
            cid = secrets.token_hex(8)
            title = _auto_title(text) if role == "user" else "New conversation"
            db.execute(
                "INSERT INTO conversations(id, owner, title, created, updated) VALUES(?,?,?,?,?)",
                (cid, uid, title, now, now),
            )
        elif role == "user":
            existing = db.execute(
                "SELECT title FROM conversations WHERE id=? AND owner=?", (cid, uid)
            ).fetchone()
            if existing and existing["title"] == "New conversation":
                db.execute(
                    "UPDATE conversations SET title=?, updated=? WHERE id=? AND owner=?",
                    (_auto_title(text), now, cid, uid),
                )
            else:
                db.execute(
                    "UPDATE conversations SET updated=? WHERE id=? AND owner=?",
                    (now, cid, uid),
                )
        else:
            db.execute(
                "UPDATE conversations SET updated=? WHERE id=? AND owner=?",
                (now, cid, uid),
            )
        db.execute(
            "INSERT INTO messages(conversation_id, owner, role, text, trace, cards, created) VALUES(?,?,?,?,?,?,?)",
            (
                cid,
                uid,
                role,
                text,
                json.dumps(trace) if trace else None,
                json.dumps(cards) if cards else None,
                now,
            ),
        )
    return cid


def validate(cart, p):
    for k in cart:
        d = dishes[k]
        r = restaurants[d["restaurant_id"]]
        if not r["is_open"] or r["city"] != p["city"] or not safe(d, p):
            raise Denied("Dish unavailable for this profile")
    if len({dishes[k]["restaurant_id"] for k in cart}) > 1:
        raise Denied("Choose dishes from one restaurant")
    if cart_view(cart)["total"] > p["budget"]:
        raise Denied(
            "Cart exceeds your saved budget. Update your profile to approve a larger budget."
        )


def simulate(db):
    step = max(1, int(os.getenv("TWIGGY_STEP_SECONDS", "60")))
    for o in db.execute(
        "SELECT id,created FROM orders WHERE status NOT IN ('CANCELLED','DELIVERED')"
    ).fetchall():
        status = states[min(4, max(0, int((time.time() - o["created"]) / step)))]
        db.execute("UPDATE orders SET status=? WHERE id=?", (status, o["id"]))


def operate(uid, name, args):
    with transaction() as db:
        user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        p = json.loads(user["profile"])
        cart = json.loads(user["cart"])
        if name in ("search_restaurants", "get_menu"):
            rid = args.get("restaurantId")
            matches = []
            for d in dishes.values():
                r = restaurants[d["restaurant_id"]]
                eta = d["prep_minutes"] + travel_minutes[r["id"]]
                if (
                    r["city"] != p["city"]
                    or (args.get("city") and args["city"] != r["city"])
                    or not r["is_open"]
                    or not safe(d, p, args.get("exclude") or [])
                    or (rid and rid != r["id"])
                    or (
                        args.get("cuisine")
                        and args["cuisine"].lower() != r["cuisine"].lower()
                    )
                    or (args.get("veg") and d["veg_type"] != "veg")
                    or d["price"]
                    > min(
                        p["budget"],
                        args.get("maxPrice")
                        if args.get("maxPrice") is not None
                        else p["budget"],
                    )
                    or r["rating"] < (args.get("minRating") or 0)
                    or eta
                    > (args.get("maxEta") if args.get("maxEta") is not None else 10000)
                    or d["spice_level"] < (args.get("minSpice") or 0)
                ):
                    continue
                matches.append(dict(d, eta=eta, restaurant=r["name"]))
            if name == "get_menu":
                return {"dishes": matches}
            best = {}
            for d in sorted(matches, key=lambda x: (x["price"], x["eta"])):
                best.setdefault(d["restaurant_id"], d)
            return {
                "restaurants": [
                    {
                        "id": k,
                        "name": v["restaurant"],
                        "rating": restaurants[k]["rating"],
                        "eta": v["eta"],
                        "price": v["price"],
                    }
                    for k, v in best.items()
                ]
            }
        if name == "view_cart":
            return dict(cart_view(cart), budget=p["budget"])
        if name == "add_to_cart":
            if args.get("expectedItems") is not None and args["expectedItems"] != cart:
                raise Denied("Cart changed. Ask for a fresh suggestion.")
            k = args["dishId"]
            q = args.get("quantity", 1)
            mode = args.get("mode", "add")
            if k not in dishes or not 1 <= q <= 999:
                raise Denied("Invalid dish or quantity")
            if mode == "replace":
                old = args.get("oldDishId")
                if old not in cart:
                    raise Denied("Select an existing line")
                del cart[old]
            if mode == "remove":
                cart.pop(k, None)
            else:
                cart[k] = (cart.get(k, 0) if mode in ("add", "replace") else 0) + q
            validate(cart, p)
            db.execute(
                "UPDATE users SET cart=?,preview=NULL WHERE id=?",
                (json.dumps(cart), uid),
            )
            return cart_view(cart)
        if name in ("preview_order", "place_order"):
            validate(cart, p)
            if not cart:
                raise Denied("Cart is empty")
            view = cart_view(cart)
            if name == "preview_order":
                preview = {
                    "confirmationId": secrets.token_urlsafe(24),
                    "expiresAt": time.time() + 300,
                }
                db.execute(
                    "UPDATE users SET preview=? WHERE id=?", (json.dumps(preview), uid)
                )
                return dict(view, **preview)
            preview = json.loads(user["preview"] or "{}")
            if (
                not preview
                or preview["expiresAt"] <= time.time()
                or args["confirmationId"] != preview["confirmationId"]
            ):
                raise Denied("STALE_PREVIEW")
            if view["total"] > 2000 and (
                not preview.get("challengeResponse")
                or preview["challengeResponse"] != args.get("challengeResponse")
            ):
                preview.setdefault("challengeResponse", secrets.token_urlsafe(20))
                db.execute(
                    "UPDATE users SET preview=? WHERE id=?", (json.dumps(preview), uid)
                )
                return {
                    "challengeResponse": preview["challengeResponse"],
                    "total": view["total"],
                }
            oid = secrets.token_hex(10)
            db.execute(
                "INSERT INTO orders VALUES(?,?,?,?,?)",
                (oid, uid, json.dumps(view), time.time(), states[0]),
            )
            db.execute("UPDATE users SET cart='{}',preview=NULL WHERE id=?", (uid,))
            return dict(view, orderId=oid, status=states[0])
        simulate(db)
        order = db.execute(
            "SELECT * FROM orders WHERE id=? AND owner=?", (args["orderId"], uid)
        ).fetchone()
        if not order:
            raise Denied("Unknown order")
        status = order["status"]
        if name == "cancel_order":
            if status != "PLACED":
                raise Denied("Cancellation window has closed")
            status = "CANCELLED"
            db.execute("UPDATE orders SET status=? WHERE id=?", (status, order["id"]))
        return dict(json.loads(order["snapshot"]), orderId=order["id"], status=status)
