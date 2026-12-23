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
