"""Optional tool-calling language adapter for requests outside the local vocabulary."""

import json
import os

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class MealRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    named: list[str] = Field(default_factory=list, max_length=6)
    exclude: list[str] = Field(default_factory=list, max_length=12)
    cuisine: str | None = None
    cap: int | None = Field(default=None, ge=0)
    eta: int | None = Field(default=None, ge=0)
    quantity: int = Field(default=1, ge=1, le=999)
    minSpice: int = Field(default=0, ge=0, le=5)
    veg: bool = False
    jain: bool = False
    question: str | None = Field(default=None, max_length=200)


async def interpret(message):
    url = os.getenv("TWIGGY_MODEL_URL")
    model = os.getenv("TWIGGY_MODEL")
    if not url or not model:
        return None
    headers = {}
    if key := os.getenv("TWIGGY_MODEL_KEY"):
        headers["Authorization"] = "Bearer " + key
    function = {
        "name": "meal_request",
        "description": "Extract only requested filters. Ask one question if the request is ambiguous or unsupported.",
        "parameters": MealRequest.model_json_schema(),
    }
    instruction = (
        "Interpret the customer's meal request. Extract English dish-name terms that must all match, "
        "canonical allergen names, cuisine and integer INR caps (under N means N-1). "
        "Preserve exclusions and explicit limits. Use question for uncertain translations or unclear items."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": message},
        ],
        "tools": [{"type": "function", "function": function}],
        "tool_choice": {"type": "function", "function": {"name": "meal_request"}},
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            result = (
                (await client.post(url, json=payload, headers=headers))
                .raise_for_status()
                .json()
            )
        arguments = result["choices"][0]["message"]["tool_calls"][0]["function"][
            "arguments"
        ]
        return MealRequest.model_validate(json.loads(arguments))
    except (
        httpx.HTTPError,
        ValidationError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ):
        return MealRequest(
            question="Which dish, cuisine or dietary constraint should I search for?"
        )
