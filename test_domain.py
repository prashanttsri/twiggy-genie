import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import core


class Policy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ,
            TWIGGY_DB=str(Path(tmp.name) / "unit.sqlite"),
            TWIGGY_STEP_SECONDS="1",
        )
        env.start()
        self.addCleanup(env.stop)
        core.initialize()
        self.profile = core.Profile(
            city="Bengaluru", diet="veg", budget=1000, allergens=["peanut"]
        )
        self.uid = core.principal(core.register(self.profile)["token"])

    def call(self, name, **args):
        return core.operate(self.uid, name, args)

    def test_lifecycle_and_expiry(self):
        self.call("add_to_cart", dishId="D0001", quantity=1)
        with patch("core.time.time", return_value=100):
            p = self.call("preview_order")
        with patch("core.time.time", return_value=400):
            with self.assertRaises(core.Denied):
                self.call("place_order", confirmationId=p["confirmationId"])
            order = self.call(
                "place_order",
                confirmationId=self.call("preview_order")["confirmationId"],
            )
        for index, expected in enumerate(core.states):
            with patch("core.time.time", return_value=400 + index):
                self.assertEqual(
                    self.call("track_order", orderId=order["orderId"])["status"],
                    expected,
                )

    def test_atomic_edits(self):
        self.call("add_to_cart", dishId="D0001", quantity=2)
        for blocked in ("D0010", "D0002"):
            with self.assertRaises(core.Denied):
                self.call(
                    "add_to_cart",
                    mode="replace",
                    oldDishId="D0001",
                    dishId=blocked,
                    quantity=2,
                )
        self.assertEqual(self.call("view_cart")["total"], 686)
        with self.assertRaises(core.Denied):
            self.call("add_to_cart", dishId="D0001", quantity=3, mode="set")
        self.assertEqual(self.call("view_cart")["total"], 686)

    def test_signup_login(self):
        token = core.register(self.profile, "user@example.test", "example-password")[
            "token"
        ]
        self.assertEqual(
            core.principal(token),
            core.principal(
                core.login("user@example.test", "example-password")["token"]
            ),
        )
        with self.assertRaises(core.Denied):
            core.login("user@example.test", "incorrect")

    def test_diets_allergens_and_closed_restaurant(self):
        # Allergen alias normalization must block matching dishes without hiding safe ones.
        veg_nut_profile = {"diet": "veg", "allergens": ["Tree Nuts", "peanuts"]}
        safe_dish = next(
            d
            for d in core.dishes.values()
            if d["veg_type"] == "veg"
            and "tree_nut" not in d["allergens"]
            and "peanut" not in d["allergens"]
        )
        nut_dish = next(
            d
            for d in core.dishes.values()
            if d["veg_type"] == "veg" and "tree_nut" in d["allergens"]
        )
        self.assertTrue(core.safe(safe_dish, veg_nut_profile))
        self.assertFalse(core.safe(nut_dish, veg_nut_profile))

        # Diet enforcement across all 4 eval contract values.
        veg_dish = next(d for d in core.dishes.values() if d["veg_type"] == "veg" and d["jain_friendly"])
        non_jain_veg = next(d for d in core.dishes.values() if d["veg_type"] == "veg" and not d["jain_friendly"])
        egg_dish = next(d for d in core.dishes.values() if d["veg_type"] == "egg")
        nonveg_dish = next(d for d in core.dishes.values() if d["veg_type"] == "nonveg")
        self.assertTrue(core.safe(veg_dish, {"diet": "jain", "allergens": []}))
        self.assertFalse(core.safe(non_jain_veg, {"diet": "jain", "allergens": []}))
        self.assertTrue(core.safe(egg_dish, {"diet": "eggetarian", "allergens": []}))
        self.assertFalse(core.safe(egg_dish, {"diet": "veg", "allergens": []}))
        self.assertFalse(core.safe(nonveg_dish, {"diet": "eggetarian", "allergens": []}))
        self.assertTrue(core.safe(nonveg_dish, {"diet": "nonveg", "allergens": []}))

        # Closed restaurants cannot accept orders.
        closed = next(r for r in core.restaurants.values() if not r["is_open"])
        closed_dish = next(
            d for d in core.dishes.values() if d["restaurant_id"] == closed["id"]
        )
        u = core.principal(
            core.register(
                core.Profile(
                    city=closed["city"], diet="nonveg", budget=5000, allergens=[]
                )
            )["token"]
        )
        with self.assertRaises(core.Denied):
            core.operate(u, "add_to_cart", {"dishId": closed_dish["id"], "quantity": 1})

    def test_high_value_threshold_boundary(self):
        # Find a veg peanut-free open dish in Bengaluru with price <= 200 so we can hit <= 2000 and > 2000 cleanly.
        u = core.principal(
            core.register(
                core.Profile(
                    city="Bengaluru", diet="veg", budget=10000, allergens=["peanut"]
                )
            )["token"]
        )
        # D0001 costs ₹343 in Bengaluru: 5 × 343 = ₹1715 (<= 2000 -> places directly), 6 × 343 = ₹2058 (> 2000 -> challenge)
        core.operate(u, "add_to_cart", {"dishId": "D0001", "quantity": 5, "mode": "set"})
        p1 = core.operate(u, "preview_order", {})
        self.assertLessEqual(p1["total"], 2000)
        o1 = core.operate(u, "place_order", {"confirmationId": p1["confirmationId"]})
        self.assertEqual(o1["status"], "PLACED")

        core.operate(u, "add_to_cart", {"dishId": "D0001", "quantity": 6, "mode": "set"})
        p2 = core.operate(u, "preview_order", {})
        self.assertGreater(p2["total"], 2000)
        ch = core.operate(u, "place_order", {"confirmationId": p2["confirmationId"]})
        self.assertIn("challengeResponse", ch)
        o2 = core.operate(
            u,
            "place_order",
            {
                "confirmationId": p2["confirmationId"],
                "challengeResponse": ch["challengeResponse"],
            },
        )
        self.assertEqual(o2["status"], "PLACED")
