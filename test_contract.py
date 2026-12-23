"""Integration checks against a running instance. Each test uses fresh users."""

import os
import unittest

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = os.getenv("TWIGGY_INTERNAL_URL", "http://127.0.0.1:8000")
TOOLS = set(
    "search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()
)


class Contract(unittest.IsolatedAsyncioTestCase):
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
