"""Dialogue turns use an authenticated MCP client, including reads and edits."""

import asyncio
import json
import os
import re
from collections import defaultdict
from contextlib import suppress

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

import core
from language import interpret


class Turn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)


def extract(text):
    words = text.lower()
    cap = re.search(r"(under|below|at most|up to)\s*(?:₹|rs\.?\s*)?\s*(\d+)", words)
    minutes = re.search(r"(\d+)\s*(?:min|minute)", words)
    quantity = re.search(r"\b(?:order|get|add)\s+(\d+)", words)
    dish_words = re.sub(r"(?:no |without |allergic to )\w+", "", words)
    named = [
        w
        for w in (
            "paneer",
            "biryani",
            "chicken",
            "prawn",
            "egg",
            "dosa",
            "pizza",
            "burger",
            "fried rice",
        )
        if re.search(r"\b" + w + r"(?:s|is)?\b", dish_words)
    ]
    catalogue_names = {d["name"].lower().split(" (")[0] for d in core.dishes.values()}
    exact = next(
        (n for n in sorted(catalogue_names, key=len, reverse=True) if n in dish_words),
        None,
    )
    if exact:
        named = [exact]
    allergy = [
        a
        for a in core.labels
        if a.replace("_", " ") in words
        and any(s in words for s in ("allerg", "free", "without", "no "))
    ]
    return {
        "cap": int(cap[2]) - (cap[1] in ("under", "below")) if cap else None,
        "eta": int(minutes[1]) if minutes else None,
        "minSpice": 3 if "spicy" in words else 0,
        "exclude": allergy,
        "veg": "vegetarian" in words or "jain" in words,
        "jain": "jain" in words,
        "cuisine": "Desserts"
        if "dessert" in words
        else next(
            (
                r["cuisine"]
                for r in core.restaurants.values()
                if r["cuisine"].lower() in words
            ),
            None,
        ),
        "named": named,
        "quantity": int(quantity[1]) if quantity else 2 if "for two" in words else 1,
    }


def acceptable(d, f):
    return (
        (f["cap"] is None or d["price"] <= f["cap"])
        and (f["eta"] is None or d["eta"] <= f["eta"])
        and d["spice_level"] >= f["minSpice"]
        and not set(f["exclude"]).intersection(d["allergens"])
        and (not f["veg"] or d["veg_type"] == "veg")
        and (not f["jain"] or d["jain_friendly"])
        and all(w in d["name"].lower() for w in f["named"])
    )


async def suggest_alternative(state, call, cart, f, qty, old, remaining, available):
    # Relax the requested dish/category only. Profile restrictions are also applied by MCP.
    filters = dict(f, named=[], cuisine=None)
    options = []
    hits = await call(
        "search_restaurants",
        {
            "maxPrice": available,
            "maxEta": f["eta"],
            "exclude": f["exclude"],
            "veg": f["veg"],
            "minSpice": f["minSpice"],
        },
    )
    restaurant = (
        core.dishes[cart["items"][0]["dishId"]]["restaurant_id"]
        if cart["items"]
        else None
    )
    requested = set(" ".join(f["named"]).lower().split())
    for r in hits["restaurants"]:
        if restaurant and r["id"] != restaurant:
            continue
        for d in (await call("get_menu", {"restaurantId": r["id"]}))["dishes"]:
            if not acceptable(d, filters) or (
                old and d["spice_level"] >= old["spice_level"]
            ):
                continue
            count = min(qty, available // d["price"])
            if count:
                overlap = len(requested.intersection(d["name"].lower().split()))
                options.append(
                    (
                        (count == qty, overlap, count, -d["price"], -d["eta"], d["id"]),
                        d,
                        count,
                    )
                )
    if not options:
        if f["cap"] is not None and not old:
            state["reprice"] = f
            return f"No eligible alternative fits the remaining ₹{available} limit and your food restrictions. What new price limit, if any, would you like to use?"
        return f"No eligible alternative fits your remaining ₹{available} budget and food restrictions. Would you like to review your delivery profile?"
    _, d, count = max(options, key=lambda option: option[0])
    state["offer"] = {
        "args": {
            "dishId": d["id"],
            "quantity": count,
            "mode": "replace" if old else "add",
            "oldDishId": old["id"] if old else None,
            "expectedItems": {i["dishId"]: i["quantity"] for i in cart["items"]},
        },
        "filters": dict(filters, quantity=count),
        "cart": cart,
    }
    reason = (
        f"At your ₹{remaining + available} limit I can offer a smaller quantity."
        if count < qty
        else "I couldn't find an eligible match for your request."
    )
    return (
        f"{reason} Instead I can offer {count} × {d['name']} from {d['restaurant']} "
        f"for ₹{count * d['price']} (cart total ₹{remaining + count * d['price']}, city estimate {d['eta']} min). "
        "Would you like this alternative? Reply yes to add it."
    )


async def dialogue(text, state, call):
    msg = text.lower().strip().rstrip(".!?")
    preview = state.pop("approval", None)
    offer = state.pop("offer", None)
    reprice = state.pop("reprice", None)
    new_limit = (
        extract(msg)["cap"]
        if reprice and re.fullmatch(r"(?:under|below|at most|up to)\s*₹?\s*\d+", msg)
        else None
    )
    if reprice and new_limit is None and re.fullmatch(r"₹?\s*\d+", msg):
        new_limit = int(msg.strip("₹ "))
    if reprice and msg == "yes":
        state["reprice"] = reprice
        return "What amount should I use as your new price limit?"
    if msg == "yes" and offer:
        if await call("view_cart", {}) != offer["cart"]:
            return "Your cart or budget changed. Please request a fresh alternative."
        await call("add_to_cart", offer["args"])
        state["filters"] = offer["filters"]
        msg = "preview"
    if msg == "yes" and preview:
        result = await call("place_order", preview)
        if result.get("challenge"):
            challenge = result["challenge"]
            state["approval"] = dict(
                preview, challengeResponse=challenge["challengeResponse"]
            )
            return f"Your total is ₹{challenge['total']}. Please confirm a second time. Place this order?"
        order = result["order"]
        state.clear()
        state["order"] = order["orderId"]
        return f"Order {order['orderId']} is {order['status']}."
    if msg in ("no", "yes", "cancel preview"):
        return "Your cart is unchanged. Ask for a preview when you are ready."
    if msg.startswith(("track", "cancel")):
        oid = next(iter(re.findall(r"\b[a-f0-9]{20}\b", msg)), state.get("order"))
        if not oid:
            return "Which order ID?"
        result = await call(
            "track_order" if msg.startswith("track") else "cancel_order",
            {"orderId": oid},
        )
        return f"Order {oid} is {result['status']}."
    if msg in ("view cart", "cart"):
        cart = await call("view_cart", {})
        return f"Your cart has {len(cart['items'])} lines and totals ₹{cart['total']}."
    if msg not in ("preview", "checkout", "place order"):
        cart = await call("view_cart", {})
        edit = msg.startswith(("make it", "swap", "replace"))
        selected = cart["items"]
        if edit and len(selected) > 1:
            selected = [
                i
                for i in selected
                if i["name"].lower() in msg or i["dishId"].lower() in msg
            ]
        if edit and len(selected) != 1:
            return "Which dish would you like to change?"
        f = state.get("filters", extract(msg)) if edit else extract(msg)
        if reprice and new_limit is not None:
            f = dict(reprice, cap=new_limit)
        elif not edit:
            interpreted = await interpret(text)
            if interpreted:
                if interpreted.question:
                    return interpreted.question
                for key in ("cap", "eta"):
                    limits = [
                        v for v in (f[key], getattr(interpreted, key)) if v is not None
                    ]
                    f[key] = min(limits) if limits else None
                f["veg"] |= interpreted.veg
                f["jain"] |= interpreted.jain
                f["minSpice"] = max(f["minSpice"], interpreted.minSpice)
                f["named"] = sorted(
                    set(f["named"] + [n.lower() for n in interpreted.named])
                )
                f["exclude"] = sorted(set(f["exclude"] + interpreted.exclude))
                f["quantity"] = (
                    f["quantity"] if f["quantity"] != 1 else interpreted.quantity
                )
                f["cuisine"] = f["cuisine"] or interpreted.cuisine
        if not edit and not (
            f["named"]
            or f["cuisine"]
            or f["veg"]
            or f["minSpice"]
            or f["exclude"]
            or f["cap"] is not None
            or f["eta"] is not None
        ):
            return "Which dish or cuisine would you like?"
        if not edit and any(
            x in msg for x in ("something nice", "whatever they recommend")
        ):
            return "Which dish or cuisine would you like?"
        if msg.startswith("make it"):
            qty = 2 if "two" in msg else int(next(iter(re.findall(r"\d+", msg)), "0"))
            if not qty:
                return "What quantity would you like?"
            line = selected[0]
            if (
                f["cap"] is not None
                and cart["total"] + (qty - line["quantity"]) * line["price"] > f["cap"]
            ):
                return "That quantity exceeds your requested price limit."
            await call(
                "add_to_cart",
                {"dishId": line["dishId"], "quantity": qty, "mode": "set"},
            )
        else:
            qty = f["quantity"]
            old = core.dishes[selected[0]["dishId"]] if edit else None
            if old:
                qty = selected[0]["quantity"]
                f = dict(f, named=[], minSpice=0)
            if not old and cart["items"] and state.get("filters"):
                prior = state["filters"]
                f["exclude"] = sorted(set(f["exclude"] + prior["exclude"]))
                f["veg"] |= prior["veg"]
                f["jain"] |= prior["jain"]
                for key in ("cap", "eta"):
                    bounds = [v for v in (prior[key], f[key]) if v is not None]
                    f[key] = min(bounds) if bounds else None
            remaining_total = cart["total"] - (qty * old["price"] if old else 0)
            available = (
                min(
                    cart["budget"], f["cap"] if f["cap"] is not None else cart["budget"]
                )
                - remaining_total
            )
            if qty < 1 or available is not None and available < 0:
                return "No dish fits that quantity and limit."
            hits = await call(
                "search_restaurants",
                {
                    "maxPrice": available // qty if available is not None else None,
                    "maxEta": f["eta"],
                    "exclude": f["exclude"],
                    "veg": f["veg"],
                    "minSpice": f["minSpice"],
                    "cuisine": f["cuisine"],
                },
            )
            choice = None
            for r in hits["restaurants"]:
                if (
                    cart["items"]
                    and r["id"]
                    != core.dishes[cart["items"][0]["dishId"]]["restaurant_id"]
                ):
                    continue
                menu = await call("get_menu", {"restaurantId": r["id"]})
                choices = [
                    d
                    for d in menu["dishes"]
                    if acceptable(d, f)
                    and (available is None or qty * d["price"] <= available)
                    and (not old or d["spice_level"] < old["spice_level"])
                ]
                if choices:
                    choice = min(choices, key=lambda d: (d["price"], d["eta"]))
                    break
            if not choice:
                return await suggest_alternative(
                    state, call, cart, f, qty, old, remaining_total, available
                )
            await call(
                "add_to_cart",
                {
                    "dishId": choice["id"],
                    "quantity": qty,
                    "mode": "replace" if old else "add",
                    "oldDishId": old["id"] if old else None,
                },
            )
        state["filters"] = f
    result = await call("preview_order", {})
    state["approval"] = {"confirmationId": result["confirmationId"]}
    lines = ", ".join(f"{i['quantity']} × {i['name']}" for i in result["items"])
    return f"{lines}. Total ₹{result['total']} · city estimate {result['eta']} min. Place this order? Reply yes."


def chat_router(owner):
    router = APIRouter()
    locks = defaultdict(asyncio.Lock)

    @router.post("/api/chat")
    async def chat(body: Turn, request: Request):
        uid = owner.get()
        headers = {"Authorization": request.headers["authorization"]}
        queue = asyncio.Queue()

        async def produce():
            async with locks[uid]:
                try:
                    with core.transaction() as db:
                        state = json.loads(
                            db.execute(
                                "SELECT dialogue FROM users WHERE id=?", (uid,)
                            ).fetchone()[0]
                        )
                    base = os.getenv("TWIGGY_INTERNAL_URL", "http://127.0.0.1:8000")
                    async with httpx.AsyncClient(headers=headers, timeout=30) as http:
                        async with streamable_http_client(
                            base + "/mcp", http_client=http
                        ) as (read, write, _):
                            async with ClientSession(read, write) as session:
                                await session.initialize()

                                async def call(name, args):
                                    await queue.put({"tool": name})
                                    result = await session.call_tool(name, args)
                                    if result.isError:
                                        raise core.Denied(
                                            result.content[0].text.split(": ", 1)[-1]
                                        )
                                    return result.structuredContent

                                try:
                                    reply = await dialogue(body.message, state, call)
                                except core.Denied as exc:
                                    reply = str(exc)
                                cart = await call("view_cart", {})
                                with core.transaction() as db:
                                    db.execute(
                                        "UPDATE users SET dialogue=? WHERE id=?",
                                        (json.dumps(state), uid),
                                    )
                                for word in reply.split(" "):
                                    await queue.put({"delta": word + " "})
                                await queue.put({"cart": cart})
                except Exception:
                    await queue.put(
                        {
                            "error": "The ordering service could not finish this turn. Refresh the cart before retrying."
                        }
                    )
                finally:
                    await queue.put(None)

        async def stream():
            task = asyncio.create_task(produce())
            try:
                while (event := await queue.get()) is not None:
                    yield json.dumps(event) + "\n"
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    return router
