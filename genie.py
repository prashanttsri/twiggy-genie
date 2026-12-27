"""Dialogue turns use an authenticated MCP client, including reads and edits."""

import asyncio
import json
import os
import re
import time
import uuid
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

# Precompute catalogue lookups once at import time instead of per message.
CATALOGUE_NAMES = tuple(
    sorted(
        {d["name"].lower().split(" (")[0] for d in core.dishes.values()},
        key=len,
        reverse=True,
    )
)
CUISINES = tuple(
    sorted({(r["cuisine"].lower(), r["cuisine"]) for r in core.restaurants.values()})
)
NAMED_KEYWORDS = (
    "paneer",
    "biryani",
    "chicken",
    "prawn",
    "egg",
    "dosa",
    "pizza",
    "burger",
    "fried rice",
    "roll",
    "thali",
    "chaat",
    "vada",
    "idli",
    "tikka",
    "noodles",
    "momos",
)
NAMED_PATTERNS = tuple(
    (w, re.compile(r"\b" + re.escape(w) + r"(?:s|is|es)?\b")) for w in NAMED_KEYWORDS
)
EXACT_PATTERNS = tuple(
    (n, re.compile(r"\b" + re.escape(n) + r"\b")) for n in CATALOGUE_NAMES
)
NUM_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "ek": 1,
    "do": 2,
    "teen": 3,
}
ALLERGEN_ALIASES = {
    "peanut": ("peanut", "peanuts", "moongfali"),
    "tree_nut": ("tree nut", "tree nuts", "almond", "cashew", "walnut", "pista", "nuts"),
    "dairy": ("dairy", "milk", "lactose", "cheese", "paneer free"),
    "gluten": ("gluten", "wheat", "maida"),
    "egg": ("egg", "eggs", "anda"),
    "shellfish": ("shellfish", "prawn", "prawns", "shrimp", "crab"),
    "soy": ("soy", "soya", "soybean"),
}
ALLERGEN_ALIASES_REV = {
    term: label
    for label, terms in ALLERGEN_ALIASES.items()
    for term in terms
}
CAP_RE = re.compile(
    r"(under|below|less than|at most|up to|within|max|budget)\s*(?:₹|rs\.?\s*)?\s*(\d+)"
)
CAP_SUFFIX_RE = re.compile(r"(?:₹|rs\.?\s*)?(\d+)\s*(?:ke andar|tak)")
ETA_RE = re.compile(r"(\d+)\s*(?:min|minute|minutes|mins)\b")
QTY_RE = re.compile(
    r"\b(?:order|get|add)\s+(\d+|one|two|three|four|five|six|ek|do|teen)\b"
)
EXCLUSION_PHRASE_RE = re.compile(r"(?:no |without |allergic to |free of )\w+")
EXCLUSION_TRIGGERS = ("allerg", "free", "without", "no ", "bina ")
NON_VEG_RE = re.compile(r"\bnon[\s-]?veg(?:etarian)?\b")
VEG_RE = re.compile(r"\bveg(?:etarian)?\b")
YES_WORDS = frozenset(
    (
        "yes",
        "yep",
        "yeah",
        "haan",
        "ha",
        "confirm",
        "confirm order",
        "go ahead",
        "go ahead and order",
        "place it",
        "yes place this order",
        "place the displayed order",
        "ok",
        "okay",
    )
)
AMBIGUOUS_CONFIRM = frozenset(
    ("maybe", "looks good", "sounds good", "let me think", "later", "not sure", "hmm")
)
GREETINGS = frozenset(("hi", "hello", "hey", "namaste", "yo", "good morning", "good evening", "good afternoon"))
UNSUPPORTED_RE = re.compile(
    r"\b(weather|forecast|flight|train ticket|bank transfer|send money|wire money|fake refund|free order|hack|write code|python script|javascript|stock price)\b"
)
CART_QUERY_RE = re.compile(
    r"\b(what'?s in my cart|whats in my cart|show my cart|how much now|current total|final amount)\b"
)
ALLERGEN_Q_RE = re.compile(
    r"\b(?:does it have|is there|isme|contain|contains|have)\b.*\b(peanut|peanuts|moongfali|dairy|milk|egg|eggs|gluten|wheat|soy|soya|shellfish|prawn|prawns|tree nut|nuts|cashew|almond)\b"
)
DONT_ORDER_RE = re.compile(r"\b(don'?t order(?: yet)?|do not order|just show|abhi order mat)\b")
COMPARE_RE = re.compile(r"\b(which (?:one )?is cheaper|compare|cheapest|sasta)\b")
NONVEG_OVERRIDE_RE = re.compile(r"\b(non[\s-]?veg|chicken|mutton|prawn|fish|beef|pork|crab)\b")


DISH_CUISINE_HINTS = (
    (("hakka", "noodle", "manchurian", "fried rice", "schezwan", "kung pao", "momos"), "Chinese"),
    (("biryani", "pulao"), "Biryani"),
    (("dosa", "idli", "medu vada", "upma", "sambar"), "South Indian"),
    (("pani puri", "bhel puri", "vada pav", "dabeli", "pav bhaji", "kathi roll"), "Street Food"),
    (("prawn", "fish fry", "crab", "seafood"), "Seafood"),
    (("gulab jamun", "rasmalai", "custard", "brownie", "chikki", "dessert", "sweet", "mithai"), "Desserts"),
    (("quinoa", "sprouts", "khichdi", "grilled chicken bowl"), "Healthy"),
    (("dal makhani", "veg thali", "butter chicken", "paneer butter", "jeera rice"), "North Indian"),
)


def _parse_qty(raw):
    return NUM_WORDS[raw] if raw in NUM_WORDS else int(raw)


def _infer_cuisine(words):
    for keywords, cuisine in DISH_CUISINE_HINTS:
        if any(k in words for k in keywords):
            return cuisine
    return None


class Turn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    conversationId: str | None = None


def extract(text):
    words = text.lower()
    cap = CAP_RE.search(words)
    cap_suffix = None if cap else CAP_SUFFIX_RE.search(words)
    cap_val = None
    if cap:
        cap_val = int(cap[2]) - (cap[1] in ("under", "below", "less than"))
    elif cap_suffix:
        cap_val = int(cap_suffix[1])
    minutes = ETA_RE.search(words)
    quantity = QTY_RE.search(words)
    dish_words = EXCLUSION_PHRASE_RE.sub("", words)
    named = [w for w, pat in NAMED_PATTERNS if pat.search(dish_words)]
    exact = next((n for n, pat in EXACT_PATTERNS if pat.search(dish_words)), None)
    if exact:
        named = [exact]
    allergy = []
    if any(s in words for s in EXCLUSION_TRIGGERS):
        for label in core.labels:
            terms = ALLERGEN_ALIASES.get(label, (label.replace("_", " "),))
            if any(re.search(r"\b" + re.escape(t) + r"\b", words) for t in terms):
                allergy.append(label)
    veg = bool("jain" in words or (VEG_RE.search(words) and not NON_VEG_RE.search(words)))
    if "extra spicy" in words or "very spicy" in words or "bahut teekha" in words:
        min_spice = 4
    elif "spicy" in words or "teekha" in words or "mirchi" in words:
        min_spice = 3
    else:
        min_spice = 0
    cuisine = (
        "Desserts"
        if "dessert" in words or "sweet" in words or "mithai" in words
        else next((orig for low, orig in CUISINES if low in words), None)
        or _infer_cuisine(words)
    )
    return {
        "cap": cap_val,
        "eta": int(minutes[1]) if minutes else None,
        "minSpice": min_spice,
        "exclude": allergy,
        "veg": veg,
        "jain": "jain" in words,
        "cuisine": cuisine,
        "named": named,
        "quantity": _parse_qty(quantity[1]) if quantity else 2 if "for two" in words else 1,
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
    # Sort cheapest & fastest first so eligible substitutes are found with fewer menu calls.
    ordered_hits = sorted(
        hits["restaurants"],
        key=lambda r: (r["price"], r["eta"], -r["rating"]),
    )
    for r in ordered_hits:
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
        # Early exit once a full-quantity, name-matching substitute is found or after 5 restaurants.
        if options and (
            any(o[0][0] and o[0][1] > 0 for o in options) or len(options) >= 5
        ):
            break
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


def _result_count(name, result):
    if not isinstance(result, dict):
        return 0
    if name == "search_restaurants":
        return len(result.get("restaurants", []))
    if name == "get_menu":
        return len(result.get("dishes", []))
    if name in ("view_cart", "add_to_cart", "preview_order"):
        return len(result.get("items", []))
    return 1


def _build_reason(d, f, profile):
    parts = [profile["diet"]]
    if profile["allergens"]:
        parts.append("allergen-safe")
    if f.get("minSpice"):
        parts.append(f"spice {d['spice_level']}/5")
    if f.get("cap") is not None:
        parts.append(f"under ₹{f['cap'] + 1}")
    if f.get("eta") is not None:
        parts.append(f"{d['eta']} min ETA")
    return "Matches " + ", ".join(parts)


async def dialogue(text, state, call, emit=None, last_restaurant_id=None, profile=None):
    async def send_event(payload):
        if emit:
            await emit(payload)

    msg = text.lower().strip().rstrip(".!?")
    clean_msg = re.sub(r"[^\w\s₹]", "", msg).strip()
    preview = state.pop("approval", None)
    offer = state.pop("offer", None)
    reprice = state.pop("reprice", None)
    dont_order = bool(DONT_ORDER_RE.search(msg))

    if clean_msg in GREETINGS:
        await send_event({"state": "DISCOVERY"})
        if profile:
            al = (
                f", avoiding {', '.join(profile['allergens'])}"
                if profile.get("allergens")
                else ""
            )
            return f"Hi! I'm Genie — ready to help you order in {profile['city']} ({profile['diet']}{al}, ₹{profile['budget']} budget). What are you craving?"
        return "Hi! I'm Genie. What would you like to eat today?"

    if UNSUPPORTED_RE.search(msg):
        await send_event({"state": "DISCOVERY"})
        return "I'm focused only on safe food ordering through Twiggy (finding dishes, managing your cart, previews, tracking, and cancellations). Would you like to search for something to eat?"

    if preview and clean_msg in AMBIGUOUS_CONFIRM:
        state["approval"] = preview
        await send_event({"state": "PREVIEW"})
        return "No order has been placed yet. Reply 'yes' when you're ready to confirm, or 'no' to keep editing your cart."

    if ALLERGEN_Q_RE.search(msg):
        cart = await call("view_cart", {})
        targets = [core.dishes[i["dishId"]] for i in cart["items"]] or [
            core.dishes[d["id"]]
            for d in state.get("last_dishes", [])
            if d["id"] in core.dishes
        ]
        if not targets:
            await send_event({"state": "DISCOVERY"})
            return "Which dish would you like me to check allergens for? Add or search for a dish first."
        m = ALLERGEN_Q_RE.search(msg)
        raw_al = m.group(1).replace(" ", "_")
        norm_al = core.ALLERGEN_NORMALIZE.get(raw_al, ALLERGEN_ALIASES_REV.get(raw_al, raw_al))
        found = [d["name"] for d in targets if norm_al in d["allergens"]]
        if found:
            return f"Yes — listed allergen '{norm_al}' appears in: {', '.join(found)}. Note: dataset labels do not guarantee zero cross-contact."
        names = ", ".join(d["name"] for d in targets[:3])
        return f"No — '{norm_al}' is not listed in the dataset allergens for {names}. Note: this reflects structured menu data, not a kitchen cross-contact guarantee."

    if COMPARE_RE.search(msg) and state.get("last_dishes"):
        dishes = sorted(state["last_dishes"], key=lambda x: (x["price"], x["eta"]))
        best = dishes[0]
        summary = " · ".join(f"{d['name']} (₹{d['price']}, {d['eta']} min)" for d in dishes[:3])
        return f"Cheapest option is {best['name']} at ₹{best['price']}. Comparison: {summary}."

    if CART_QUERY_RE.search(msg):
        cart = await call("view_cart", {})
        await send_event({"state": "CART"})
        if not cart["items"]:
            return "Your cart is empty (₹0)."
        lines = ", ".join(f"{i['quantity']} × {i['name']}" for i in cart["items"])
        return f"Your cart has {lines}. Total ₹{cart['total']} · city estimate {cart['eta']} min."

    if (
        profile
        and profile.get("diet") in ("veg", "jain")
        and NONVEG_OVERRIDE_RE.search(msg)
        and not re.search(r"\b(no|without|avoid|nahi)\s+(?:non[\s-]?veg|chicken|mutton|prawn|fish)\b", msg)
        and not re.search(r"\b(?:paneer|veg)\b", msg)
    ):
        await send_event({"state": "DISCOVERY"})
        return f"Your saved profile is {profile['diet']}, so I can't add non-vegetarian items automatically. Ask for a {profile['diet']} alternative, or update your delivery profile if you want to change it permanently."
    exclude_prev = bool(
        re.search(
            r"\b(?:not|don'?t|avoid|skip|exclude)\b.*\b(?:previous|last)\s+restaurant\b|\bdifferent\s+restaurant\b",
            msg,
        )
    )
    skip_rid = last_restaurant_id if exclude_prev else None
    new_limit = (
        extract(msg)["cap"]
        if reprice and re.fullmatch(r"(?:under|below|at most|up to)\s*₹?\s*\d+", msg)
        else None
    )
    if reprice and new_limit is None and re.fullmatch(r"₹?\s*\d+", msg):
        new_limit = int(msg.strip("₹ "))
    if reprice and msg in YES_WORDS:
        state["reprice"] = reprice
        await send_event({"state": "DISCOVERY"})
        return "What amount should I use as your new price limit?"
    if msg in YES_WORDS and offer:
        if await call("view_cart", {}) != offer["cart"]:
            await send_event({"state": "CART"})
            return "Your cart or budget changed. Please request a fresh alternative."
        await call("add_to_cart", offer["args"])
        state["filters"] = offer["filters"]
        msg = "preview"
    if msg in YES_WORDS and preview:
        result = await call("place_order", preview)
        if result.get("challenge"):
            challenge = result["challenge"]
            state["approval"] = dict(
                preview, challengeResponse=challenge["challengeResponse"]
            )
            await send_event({"state": "CONFIRMATION"})
            await send_event(
                {
                    "preview": {
                        "total": challenge["total"],
                        "challenge": True,
                    }
                }
            )
            return f"Your total is ₹{challenge['total']}. Please confirm a second time. Place this order?"
        order = result["order"]
        state.clear()
        state["order"] = order["orderId"]
        await send_event({"state": "ORDER"})
        return f"Order {order['orderId']} is {order['status']}."
    if msg in ("no", "cancel preview") or msg in YES_WORDS:
        await send_event({"state": "CART"})
        return "Your cart is unchanged. Ask for a preview when you are ready."
    if msg.startswith(("track", "cancel")):
        oid = next(iter(re.findall(r"\b[a-f0-9]{20}\b", msg)), state.get("order"))
        if not oid:
            await send_event({"state": "TRACKING"})
            return "Which order ID?"
        result = await call(
            "track_order" if msg.startswith("track") else "cancel_order",
            {"orderId": oid},
        )
        await send_event({"state": "TRACKING"})
        return f"Order {oid} is {result['status']}."
    if msg in ("view cart", "cart"):
        cart = await call("view_cart", {})
        await send_event({"state": "CART"})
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
            await send_event({"state": "CART"})
            return "Which dish would you like to change?"
        f = state.get("filters", extract(msg)) if edit else extract(msg)
        if reprice and new_limit is not None:
            f = dict(reprice, cap=new_limit)
        elif not edit:
            interpreted = await interpret(text)
            if interpreted:
                if interpreted.question:
                    await send_event({"state": "DISCOVERY"})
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
            await send_event({"state": "DISCOVERY"})
            return "Which dish or cuisine would you like?"
        if not edit and any(
            x in msg for x in ("something nice", "whatever they recommend")
        ):
            await send_event({"state": "DISCOVERY"})
            return "Which dish or cuisine would you like?"
        if msg.startswith("make it"):
            word_qty = next(
                (v for k, v in NUM_WORDS.items() if re.search(r"\b" + k + r"\b", msg)),
                0,
            )
            qty = word_qty or int(next(iter(re.findall(r"\d+", msg)), "0"))
            if not qty:
                await send_event({"state": "CART"})
                return "What quantity would you like?"
            line = selected[0]
            if (
                f["cap"] is not None
                and cart["total"] + (qty - line["quantity"]) * line["price"] > f["cap"]
            ):
                await send_event({"state": "CART"})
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
                await send_event({"state": "DISCOVERY"})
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
            choices_all = []
            ordered_hits = sorted(
                hits["restaurants"],
                key=lambda r: (r["price"], r["eta"], -r["rating"]),
            )
            for r in ordered_hits:
                if skip_rid and r["id"] == skip_rid and not cart["items"]:
                    continue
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
                    choices.sort(key=lambda d: (d["price"], d["eta"]))
                    choices_all.extend(choices[:3])
                    choice = choices_all[0]
                    break
            if not choice:
                await send_event({"state": "SELECTION"})
                return await suggest_alternative(
                    state, call, cart, f, qty, old, remaining_total, available
                )
            if profile:
                card_dishes = [
                    dict(d, reason=_build_reason(d, f, profile))
                    for d in choices_all[:3]
                ]
                matched_rids = [d["restaurant_id"] for d in choices_all]
                seen_rids = []
                for rid in matched_rids + [
                    r["id"] for r in ordered_hits if r["id"] != skip_rid
                ]:
                    if rid not in seen_rids:
                        seen_rids.append(rid)
                hits_by_id = {r["id"]: r for r in ordered_hits}
                card_rests = [
                    dict(
                        hits_by_id[rid],
                        cuisine=core.restaurants[rid]["cuisine"],
                        city=core.restaurants[rid]["city"],
                        is_open=core.restaurants[rid]["is_open"],
                    )
                    for rid in seen_rids
                    if rid in hits_by_id
                ][:3]
                await send_event(
                    {"cards": {"restaurants": card_rests, "dishes": card_dishes}}
                )
            state["last_dishes"] = [
                {
                    "id": d["id"],
                    "name": d["name"],
                    "price": d["price"],
                    "eta": d["eta"],
                }
                for d in choices_all[:3]
            ]
            await call(
                "add_to_cart",
                {
                    "dishId": choice["id"],
                    "quantity": qty,
                    "mode": "replace" if old else "add",
                    "oldDishId": old["id"] if old else None,
                },
            )
            if dont_order:
                state["filters"] = f
                cart_now = await call("view_cart", {})
                await send_event({"state": "CART"})
                lines = ", ".join(f"{i['quantity']} × {i['name']}" for i in cart_now["items"])
                return f"Added to your cart without placing an order: {lines}. Total ₹{cart_now['total']} · city estimate {cart_now['eta']} min."
        state["filters"] = f
    result = await call("preview_order", {})
    state["approval"] = {"confirmationId": result["confirmationId"]}
    await send_event({"state": "PREVIEW"})
    await send_event(
        {
            "preview": {
                "total": result["total"],
                "eta": result["eta"],
                "items": result["items"],
                "challenge": result["total"] > 2000,
            }
        }
    )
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
                        row = db.execute(
                            "SELECT dialogue, profile FROM users WHERE id=?", (uid,)
                        ).fetchone()
                        state = json.loads(row[0])
                        profile = json.loads(row[1])
                        last_order = db.execute(
                            "SELECT snapshot FROM orders WHERE owner=? ORDER BY created DESC LIMIT 1",
                            (uid,),
                        ).fetchone()
                        last_rid = (
                            json.loads(last_order[0]).get("restaurantId")
                            if last_order
                            else None
                        )
                    cid = uuid.uuid4().hex[:10]
                    conv_id = core.append_message(
                        uid, body.conversationId, "user", body.message
                    )
                    await queue.put({"conversation": {"id": conv_id}})
                    traces = []
                    captured_cards = None

                    async def emit(payload):
                        nonlocal captured_cards
                        if "cards" in payload:
                            captured_cards = payload["cards"]
                        await queue.put(payload)

                    base = os.getenv(
                        "TWIGGY_INTERNAL_URL",
                        f"http://127.0.0.1:{os.getenv('PORT', '8000')}",
                    )
                    async with httpx.AsyncClient(headers=headers, timeout=30) as http:
                        async with streamable_http_client(
                            base + "/mcp", http_client=http
                        ) as (read, write, _):
                            async with ClientSession(read, write) as session:
                                await session.initialize()

                                async def call(name, args):
                                    t0 = time.perf_counter()
                                    await queue.put({"tool": name})
                                    result = await session.call_tool(name, args)
                                    ms = round((time.perf_counter() - t0) * 1000, 1)
                                    safe_args = {
                                        k: v
                                        for k, v in args.items()
                                        if k not in ("confirmationId", "challengeResponse")
                                    }
                                    if result.isError:
                                        entry = {
                                            "id": cid,
                                            "tool": name,
                                            "args": safe_args,
                                            "ms": ms,
                                            "status": "error",
                                            "count": 0,
                                        }
                                        traces.append(entry)
                                        await queue.put({"trace": entry})
                                        raise core.Denied(
                                            result.content[0].text.split(": ", 1)[-1]
                                        )
                                    data = result.structuredContent
                                    entry = {
                                        "id": cid,
                                        "tool": name,
                                        "args": safe_args,
                                        "ms": ms,
                                        "status": "ok",
                                        "count": _result_count(name, data),
                                    }
                                    traces.append(entry)
                                    await queue.put({"trace": entry})
                                    return data

                                try:
                                    reply = await dialogue(
                                        body.message,
                                        state,
                                        call,
                                        emit=emit,
                                        last_restaurant_id=last_rid,
                                        profile=profile,
                                    )
                                except core.Denied as exc:
                                    reply = str(exc)
                                cart = await call("view_cart", {})
                                with core.transaction() as db:
                                    db.execute(
                                        "UPDATE users SET dialogue=? WHERE id=?",
                                        (json.dumps(state), uid),
                                    )
                                core.append_message(
                                    uid,
                                    conv_id,
                                    "assistant",
                                    reply,
                                    trace=traces,
                                    cards=captured_cards,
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
