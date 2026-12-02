"""Challenge 3: the OrderRequest schema.

One Pydantic model is the single source of truth:
  * strict_json_schema() turns it into the JSON schema we send to the API
    (structured-output mode), so the model is constrained while it generates;
  * OrderRequest.model_validate_json() validates every reply, including
    business rules a JSON schema can't express (the @model_validator parts).

MULTI-INTENT RULE (explicitly defined by this schema)
-----------------------------------------------------
An email can contain several requests. We record ALL of them:
  * `intent`             = the single PRIMARY intent, chosen by fixed priority
                           complaint > return > order > status > other
  * `additional_intents` = every other intent present (no duplicates,
                           never repeats the primary one)
So "where is MS-10495? also send 12 brass valves" -> intent=order,
additional_intents=[status]. The validator rejects any reply that breaks
this rule, which triggers a repair attempt.
"""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Intent = Literal["order", "status", "complaint", "return", "other"]
Unit = Literal["each", "ft", "m", "box", "pack", "kit", "case", "lb", "gal"]
Urgency = Literal["low", "normal", "high"]

# Highest priority first. Used to pick the primary intent deterministically.
INTENT_PRIORITY = ["complaint", "return", "order", "status", "other"]

SKU_PATTERN = r"^MS-[A-Z]{3}[0-9]{4}$"        # e.g. MS-VLV0200
ORDER_ID_PATTERN = r"^MS-[0-9]{5}$"           # e.g. MS-10422


class Customer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        description="Person's name as it appears in the email body or signature. "
                    "null if no name is written in the body (do not derive it from the address)."
    )
    email: str | None = Field(description="Sender address from the From: line.")


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str | None = Field(
        pattern=SKU_PATTERN,
        description="SKU exactly as written in the email (format MS-ABC1234). "
                    "null if the product is only described in words. Never guess a SKU.",
    )
    description: str | None = Field(
        description="The customer's own words describing the product when no SKU is given "
                    "(include size/material, e.g. '1/2 inch stainless coupling'). null if a SKU is given.",
    )
    quantity: int | None = Field(
        ge=1,
        description="Number requested, as an integer. 'a'/'an'/'one' = 1. "
                    "null if vague or missing ('a couple', 'some', 'whatever is in stock').",
    )
    unit: Unit = Field(
        description="Unit for quantity. 'each' for counted items (default). Use ft/m/etc. only when "
                    "the customer orders BY that measure. A length that is a product spec "
                    "(e.g. 'a 20 foot hose') goes in description, with unit 'each'.",
    )

    @model_validator(mode="after")
    def sku_or_description(self):
        if not self.sku and not self.description:
            raise ValueError("a line item needs a sku or a description")
        return self


class OrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer: Customer
    intent: Intent = Field(
        description="PRIMARY intent, chosen by priority complaint > return > order > status > other. "
                    "complaint = damaged/defective/wrong goods, warranty claims, billing disputes. "
                    "return = wants to send received items back (incl. asking about returning them). "
                    "order = wants to buy specific products, or asks price/quote/availability/lead time "
                    "for specific products. status = asks where an order is. "
                    "other = policy/terms questions, account setup, cancellations, anything else."
    )
    additional_intents: list[Intent] = Field(
        description="All OTHER intents present in the email, using the same definitions. "
                    "No duplicates, never repeat the primary intent. Empty list if single-intent."
    )
    order_ids: list[str] = Field(
        description="Every existing order number mentioned (format MS-12345). Empty list if none."
    )
    line_items: list[LineItem] = Field(
        description="Products the customer wants to buy, get a price/availability for, return, "
                    "or receive as a replacement. Do NOT include products mentioned only as background "
                    "(e.g. the broken item in a warranty claim, an item on a disputed invoice). "
                    "Empty list if none."
    )
    requested_date: str | None = Field(
        description="Explicit calendar date the customer needs it by, as YYYY-MM-DD. "
                    "null if no calendar date is written (relative timing like 'today' goes in urgency)."
    )
    urgency: Urgency = Field(
        description="high = explicit urgency (urgent, ASAP, rush, overnight, today, this week, demands "
                    "immediate action). low = explicitly no rush. normal = everything else."
    )
    confidence: float = Field(
        ge=0, le=1,
        description="Your confidence (0-1) that this whole extraction is correct.",
    )

    @field_validator("order_ids")
    @classmethod
    def check_order_ids(cls, ids):
        bad = [i for i in ids if not re.match(ORDER_ID_PATTERN, i)]
        if bad:
            raise ValueError(f"order ids must look like MS-12345, got {bad}")
        return ids

    @field_validator("requested_date")
    @classmethod
    def check_date(cls, value):
        if value is not None:
            date.fromisoformat(value)  # raises ValueError if not YYYY-MM-DD
        return value

    @model_validator(mode="after")
    def check_intents(self):
        extra = self.additional_intents
        if len(extra) != len(set(extra)):
            raise ValueError("additional_intents contains duplicates")
        if self.intent in extra:
            raise ValueError("additional_intents must not repeat the primary intent")
        # The primary intent must be the highest-priority intent present.
        expected = min([self.intent, *extra], key=INTENT_PRIORITY.index)
        if self.intent != expected:
            raise ValueError(
                f"primary intent must be the highest-priority one present "
                f"(complaint > return > order > status > other): expected '{expected}', "
                f"got '{self.intent}'. Move '{self.intent}' into additional_intents."
            )
        return self


def strict_json_schema(model=OrderRequest) -> dict:
    """Pydantic schema -> OpenAI strict structured-output schema.
    Strict mode needs: every property listed in `required` (optional = nullable),
    `additionalProperties: false` on every object, and no `default`/`title` keys."""
    schema = model.model_json_schema()

    def fix(node):
        if isinstance(node, dict):
            node.pop("default", None)
            node.pop("title", None)
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
                for prop in node["properties"].values():  # properties map: recurse into values only
                    fix(prop)
            for key, value in node.items():
                if key != "properties":
                    fix(value)
        elif isinstance(node, list):
            for item in node:
                fix(item)

    fix(schema)
    return schema
