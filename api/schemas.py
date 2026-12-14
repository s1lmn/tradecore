"""Wire contracts. Only identifiers are accepted from event notifications."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Key = Annotated[str, Field(min_length=1, max_length=76, pattern=r"^[a-zA-Z0-9.:_-]+$")]
SKU = Annotated[str, Field(pattern=r"^[A-Z0-9-]{1,40}$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
Qty = Annotated[int, Field(ge=1, le=10000, strict=True)]
Warehouse = Literal["N", "S"]
Channel = Literal["store", "ozon", "wb", "woo", "erp", "oneC", "moysklad"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Model):
    username: Key
    password: str = Field(min_length=1, max_length=128)


class Mapping(Model):
    channel: Channel
    external_id: Key
    sku: SKU


class Move(Model):
    sku: SKU
    warehouse: Warehouse
    kind: Literal["receipt", "inventory"]
    quantity: int = Field(ge=0, le=10000, strict=True)
    unit_cost: Money
    request_key: Key


class Transfer(Model):
    sku: SKU
    warehouse: Warehouse
    destination: Warehouse
    quantity: Qty
    request_key: Key


class Item(Model):
    external_product_id: Key
    qty: Qty
    price: PositiveMoney


class Order(Model):
    channel: Channel
    external_id: Key
    warehouse: Warehouse
    lines: list[Item] = Field(min_length=1, max_length=20)
    fee: Money = Decimal("0")
    shipping: Money = Decimal("0")
    currency: Literal["RUB"] = "RUB"


class Batch(Model):
    orders: list[Order] = Field(min_length=1, max_length=500)


class Quote(Model):
    sku: SKU
    warehouse: Warehouse
    as_of: date
    quantity: Qty | None = None


class Purchase(Quote):
    offer_id: int = Field(gt=0)
    request_key: Key


class Rate(Model):
    currency: Literal["USD", "CNY", "EUR", "KZT"]
    as_of: date
    rate: Decimal = Field(gt=0, max_digits=10, decimal_places=6)


class EventRef(BaseModel):
    id: Key


class Notification(BaseModel):
    event: Literal["payment.succeeded", "refund.succeeded"]
    object: EventRef


class Simulator(Model):
    order_id: int = Field(gt=0)
    outcome: Literal["pay", "wrong_amount", "wrong_currency", "refund"] = "pay"


class Config(Model):
    tax_rate: Decimal = Field(ge=0, le=1, decimal_places=4)
    owner_price: Literal["TradeCore", "erp"]
    owner_stock: Literal["TradeCore", "erp"]


class Sync(Model):
    source: Literal["erp", "moysklad", "oneC", "ozon", "wb", "woo"]
    scenario: Literal["normal", "version", "rate_limit", "missing", "all"] = "normal"


class ResetDemo(Model):
    confirmation: Literal["СБРОС ДЕМО"]
