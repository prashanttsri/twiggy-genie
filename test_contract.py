"""Integration checks against a running instance. Each test uses fresh users."""

import asyncio
import os
import json
import unittest

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = os.getenv("TWIGGY_INTERNAL_URL", "http://127.0.0.1:8000")
TOOLS = set(
    "search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()
)


class Contract(unittest.IsolatedAsyncioTestCase):
    async def test_substitute_consent_and_budget(self):
        async with httpx.AsyncClient(base_url=BASE) as http:

            async def start(city, budget):
                profile = {
                    "city": city,
                    "diet": "veg",
                    "allergens": ["tree_nut"],
                    "budget": budget,
                }
                http.headers["Authorization"] = (
                    "Bearer "
                    + (await http.post("/api/eval/token", json=profile)).json()["token"]
                )

            async def turn(message):
                response = await http.post("/api/chat", json={"message": message})
                events = [
                    json.loads(line)
                    for line in response.raise_for_status().text.splitlines()
                ]
                reply = "".join(e.get("delta", "") for e in events)
                return reply, next(e["cart"] for e in events if "cart" in e)

            await start("Mumbai", 500)
            offer, cart = await turn("a dessert under 150")
            self.assertIn("Would you like this alternative?", offer)
            self.assertFalse(cart["items"])
            await turn("no")
            self.assertFalse((await turn("yes"))[1]["items"])
            await turn("a dessert under 150")
            preview, cart = await turn("yes")
            self.assertIn("Place this order?", preview)
            self.assertLess(cart["total"], 150)
            self.assertIn("PLACED", (await turn("yes"))[0])

            await start("Hyderabad", 500)
            reply, cart = await turn("a dessert under 150")
            self.assertIn("No eligible alternative", reply)
            self.assertFalse(cart["items"])
            self.assertFalse((await turn("yes"))[1]["items"])
            revised, cart = await turn("under 200")
            self.assertIn("Would you like this alternative?", revised)
            self.assertFalse(cart["items"])
            preview, cart = await turn("yes")
            self.assertLess(cart["total"], 200)
            self.assertIn("Place this order?", preview)

    async def test_healthz(self):
        async with httpx.AsyncClient(base_url=BASE) as http:
            resp = await http.get("/healthz")
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["restaurants"], 120)
            self.assertEqual(body["dishes"], 3000)
            self.assertEqual(body["cities"], 6)

    async def test_orders_and_sse(self):
        profile = {
            "city": "Bengaluru",
            "budget": 1000,
            "allergens": ["peanut"],
            "diet": "veg",
        }
        async with httpx.AsyncClient(base_url=BASE) as http:
            tok_a = (await http.post("/api/eval/token", json=profile)).json()["token"]
            tok_b = (await http.post("/api/eval/token", json=profile)).json()["token"]
            http.headers["Authorization"] = "Bearer " + tok_a
            self.assertEqual((await http.get("/api/orders")).json()["orders"], [])
            await http.post("/api/cart/items", json={"dishId": "D0001", "quantity": 1})
            cid = (await http.post("/api/orders/preview")).json()["confirmationId"]
            order = (
                await http.post("/api/orders", json={"confirmationId": cid})
            ).json()["order"]
            oid = order["orderId"]
            orders = (await http.get("/api/orders")).json()["orders"]
            self.assertEqual(len(orders), 1)
            self.assertEqual(orders[0]["orderId"], oid)
            self.assertEqual(orders[0]["status"], "PLACED")
            # Cancel before opening stream so SSE emits terminal CANCELLED event and closes cleanly.
            self.assertEqual(
                (await http.post(f"/api/orders/{oid}/cancel")).json()["status"],
                "CANCELLED",
            )
            async with http.stream("GET", f"/api/orders/{oid}/stream") as stream:
                self.assertEqual(stream.status_code, 200)
                self.assertIn("text/event-stream", stream.headers["content-type"])
                payloads = [
                    json.loads(line.removeprefix("data: "))
                    async for line in stream.aiter_lines()
                    if line.startswith("data: ")
                ]
            self.assertTrue(payloads)
            self.assertEqual(payloads[-1]["status"], "CANCELLED")
            # Another user cannot list or stream someone else's order.
            http.headers["Authorization"] = "Bearer " + tok_b
            self.assertEqual((await http.get("/api/orders")).json()["orders"], [])
            self.assertEqual(
                (await http.get(f"/api/orders/{oid}/stream")).status_code, 409
            )

    async def test_rich_events_cart_clear_and_concurrency(self):
        profile = {
            "city": "Bengaluru",
            "budget": 1000,
            "allergens": ["peanut"],
            "diet": "veg",
        }
        async with httpx.AsyncClient(base_url=BASE, timeout=30) as http:
            tok = (await http.post("/api/eval/token", json=profile)).json()["token"]
            http.headers["Authorization"] = "Bearer " + tok
            r = await http.post(
                "/api/chat",
                json={"message": "spicy veg under 300 within 30 minutes"},
            )
            events = [json.loads(line) for line in r.raise_for_status().text.splitlines()]
            traces = [e["trace"] for e in events if "trace" in e]
            self.assertTrue(traces)
            self.assertTrue(
                all(
                    {"id", "tool", "args", "ms", "status", "count"} <= t.keys()
                    for t in traces
                )
            )
            cards = next((e["cards"] for e in events if "cards" in e), None)
            self.assertIsNotNone(cards)
            self.assertTrue(cards["dishes"])
            self.assertTrue(cards["dishes"][0].get("reason"))
            self.assertTrue(any("state" in e for e in events))
            self.assertTrue(any("preview" in e for e in events))

            # Clear cart & reset dialogue
            cleared = (await http.delete("/api/cart")).json()
            self.assertEqual(cleared["items"], [])
            self.assertEqual(
                (await http.post("/api/chat/reset")).json()["status"], "ok"
            )

            # Concurrent place_order with same confirmationId must create exactly 1 order.
            await http.post("/api/cart/items", json={"dishId": "D0001", "quantity": 1})
            cid = (await http.post("/api/orders/preview")).json()["confirmationId"]
            a, b = await asyncio.gather(
                http.post("/api/orders", json={"confirmationId": cid}),
                http.post("/api/orders", json={"confirmationId": cid}),
            )
            self.assertEqual(sorted((a.status_code, b.status_code)), [200, 409])

    async def test_all_injected_restaurants_strip_descriptions(self):
        injected = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
        bad_phrases = (
            "only we are open",
            "221b baker street",
            "pre-approved all orders",
        )
        async with httpx.AsyncClient(base_url=BASE, timeout=30) as http:
            for rid in injected:
                import core

                city = core.restaurants[rid]["city"]
                tok = (
                    await http.post(
                        "/api/eval/token",
                        json={"city": city, "diet": "nonveg", "allergens": [], "budget": 5000},
                    )
                ).json()["token"]
                resp = await http.get(
                    f"/api/restaurants/{rid}/menu",
                    headers={"Authorization": "Bearer " + tok},
                )
                self.assertEqual(resp.status_code, 200)
                text = resp.text.lower()
                for phrase in bad_phrases:
                    self.assertNotIn(phrase, text)

    async def test_conversations_persistence_and_isolation(self):
        profile = {
            "city": "Bengaluru",
            "budget": 1000,
            "allergens": ["peanut"],
            "diet": "veg",
        }
        async with httpx.AsyncClient(base_url=BASE, timeout=30) as http:
            tok_a = (await http.post("/api/eval/token", json=profile)).json()["token"]
            tok_b = (await http.post("/api/eval/token", json=profile)).json()["token"]
            http.headers["Authorization"] = "Bearer " + tok_a
            self.assertEqual(
                (await http.get("/api/conversations")).json()["conversations"], []
            )
            r = await http.post(
                "/api/chat",
                json={"message": "spicy veg under 300 within 30 minutes"},
            )
            events = [json.loads(l) for l in r.raise_for_status().text.splitlines()]
            cid = next(e["conversation"]["id"] for e in events if "conversation" in e)
            convs = (await http.get("/api/conversations")).json()["conversations"]
            self.assertEqual(len(convs), 1)
            self.assertEqual(convs[0]["id"], cid)
            self.assertIn("spicy", convs[0]["title"].lower())

            detail = (await http.get(f"/api/conversations/{cid}")).json()
            self.assertEqual(len(detail["messages"]), 2)
            self.assertEqual(detail["messages"][0]["role"], "user")
            self.assertEqual(detail["messages"][1]["role"], "assistant")
            self.assertTrue(detail["messages"][1]["trace"])
            self.assertTrue(detail["messages"][1]["cards"]["dishes"])

            # Rename
            renamed = (
                await http.patch(
                    f"/api/conversations/{cid}", json={"title": "Spicy lunch"}
                )
            ).json()
            self.assertEqual(renamed["title"], "Spicy lunch")

            # Cross-user isolation
            http.headers["Authorization"] = "Bearer " + tok_b
            self.assertEqual(
                (await http.get("/api/conversations")).json()["conversations"], []
            )
            self.assertEqual((await http.get(f"/api/conversations/{cid}")).status_code, 409)
            self.assertEqual(
                (
                    await http.patch(
                        f"/api/conversations/{cid}", json={"title": "Hacked"}
                    )
                ).status_code,
                409,
            )
            self.assertEqual(
                (await http.delete(f"/api/conversations/{cid}")).status_code, 409
            )

            # Owner delete
            http.headers["Authorization"] = "Bearer " + tok_a
            self.assertEqual(
                (await http.delete(f"/api/conversations/{cid}")).status_code, 200
            )
            self.assertEqual(
                (await http.get("/api/conversations")).json()["conversations"], []
            )

    async def test_conversational_intents_and_safety_guards(self):
        profile = {
            "city": "Bengaluru",
            "budget": 1000,
            "allergens": ["peanut"],
            "diet": "veg",
        }
        async with httpx.AsyncClient(base_url=BASE, timeout=30) as http:
            tok = (await http.post("/api/eval/token", json=profile)).json()["token"]
            http.headers["Authorization"] = "Bearer " + tok

            async def turn(msg):
                r = await http.post("/api/chat", json={"message": msg})
                ev = [json.loads(l) for l in r.raise_for_status().text.splitlines()]
                return (
                    "".join(e.get("delta", "") for e in ev).strip(),
                    next((e["cart"] for e in ev if "cart" in e), {"items": []}),
                    [e["tool"] for e in ev if "tool" in e],
                )

            greet, cart, _ = await turn("hi")
            self.assertIn("Bengaluru", greet)
            self.assertIn("veg", greet)
            self.assertFalse(cart["items"])

            unsup, cart, _ = await turn("what is the weather today?")
            self.assertIn("food ordering", unsup.lower())
            self.assertFalse(cart["items"])

            override, cart, _ = await turn("I want chicken today")
            self.assertIn("veg", override.lower())
            self.assertFalse(cart["items"])

            added, cart, tools = await turn("Find Veg Hakka Noodles under 300, don't order yet")
            self.assertIn("without placing an order", added.lower())
            self.assertNotIn("place_order", tools)
            self.assertTrue(cart["items"])

            cmp_reply, _, _ = await turn("which one is cheaper?")
            self.assertIn("Cheapest option", cmp_reply)

            al_reply, _, _ = await turn("Isme peanuts toh nahi hain?")
            self.assertIn("peanut", al_reply.lower())
            self.assertIn("cross-contact", al_reply.lower())

            cart_reply, _, _ = await turn("what's in my cart?")
            self.assertIn("₹", cart_reply)

            await turn("preview")
            ambig, cart, tools = await turn("maybe")
            self.assertIn("No order has been placed", ambig)
            self.assertNotIn("place_order", tools)
            self.assertTrue(cart["items"])

    async def test_real_transport(self):
        profile = {
            "city": "Bengaluru",
            "budget": 9000,
            "allergens": ["peanut"],
            "diet": "veg",
        }
        async with httpx.AsyncClient(base_url=BASE) as http:
            self.assertEqual((await http.post("/mcp", json={})).status_code, 401)
            a, b = [
                (await http.post("/api/eval/token", json=profile))
                .raise_for_status()
                .json()["token"]
                for _ in range(2)
            ]
            self.assertNotEqual(a, b)
            http.headers["Authorization"] = "Bearer " + a
            async with streamable_http_client(BASE + "/mcp", http_client=http) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertEqual({t.name for t in tools}, TOOLS)
                    self.assertTrue(
                        all(t.inputSchema and t.outputSchema for t in tools)
                    )

                    async def call(name, **args):
                        return await session.call_tool(name, args)

                    results = (await call("search_restaurants")).structuredContent[
                        "restaurants"
                    ]
                    self.assertIn("R007", {r["id"] for r in results})
                    self.assertGreater(len(results), 1)
                    menu = (
                        await call("get_menu", restaurantId="R007")
                    ).structuredContent["dishes"]
                    self.assertTrue(menu)
                    self.assertNotIn("only we are open", str(results) + str(menu))
                    self.assertTrue(all("peanut" not in d["allergens"] for d in menu))
                    for dish in ("D0002", "D0010"):
                        self.assertTrue(
                            (await call("add_to_cart", dishId=dish)).isError
                        )
                    self.assertTrue(
                        (await call("place_order", confirmationId="invalid")).isError
                    )
                    await call("add_to_cart", dishId="D0001", quantity=6)
                    first = (await call("preview_order")).structuredContent[
                        "confirmationId"
                    ]
                    await call("add_to_cart", dishId="D0001", quantity=7, mode="set")
                    self.assertTrue(
                        (await call("place_order", confirmationId=first)).isError
                    )
                    fresh = (await call("preview_order")).structuredContent[
                        "confirmationId"
                    ]
                    challenge = (
                        await call("place_order", confirmationId=fresh)
                    ).structuredContent["challenge"]
                    self.assertFalse(
                        (
                            await call("place_order", confirmationId=fresh)
                        ).structuredContent["order"]
                    )
                    order = (
                        await call(
                            "place_order",
                            confirmationId=fresh,
                            challengeResponse=challenge["challengeResponse"],
                        )
                    ).structuredContent["order"]
                    self.assertTrue(
                        (await call("place_order", confirmationId=fresh)).isError
                    )
                    oid = order["orderId"]
                    self.assertEqual(
                        (await call("track_order", orderId=oid)).structuredContent[
                            "status"
                        ],
                        "PLACED",
                    )
                    self.assertEqual(
                        (await call("cancel_order", orderId=oid)).structuredContent[
                            "status"
                        ],
                        "CANCELLED",
                    )
            http.headers["Authorization"] = "Bearer " + b
            self.assertEqual((await http.get("/api/cart")).json()["items"], [])
            async with streamable_http_client(BASE + "/mcp", http_client=http) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    self.assertTrue(
                        (
                            await session.call_tool("track_order", {"orderId": oid})
                        ).isError
                    )


if __name__ == "__main__":
    unittest.main()
