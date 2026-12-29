"""Pydantic domain schemas shared across catalog, cart, and AI layers."""

from typing import Literal
from pydantic import BaseModel, Field


AvatarAnimationState = Literal["idle", "listening", "talking", "happy"]


class Product(BaseModel):
    """Single product entry in the catalog."""

    id: str
    sku: str
    name: str
    category: str
    description: str
    price: float = Field(ge=0)
    stock: int = Field(ge=0)
    unit: str = "unidad"


class CartItem(BaseModel):
    """Item currently inside a customer's session cart."""

    product_id: str
    sku: str
    name: str
    unit_price: float
    quantity: int = Field(gt=0)
    subtotal: float


class CartSummary(BaseModel):
    """Exact server-computed cart state."""

    session_id: str
    items: list[CartItem] = Field(default_factory=list)
    total_items: int = 0
    total_amount: float = 0.0
    currency_symbol: str = "S/"
    status: Literal["open", "confirmed"] = "open"
    order_code: str | None = None
    speech_id: str | None = None


class ChatRequest(BaseModel):
    """User message sent to the sales avatar."""

    session_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=2000)
    voice: bool = False


class ToolActionLog(BaseModel):
    """Records a backend tool invocation triggered during conversation."""

    tool: str
    arguments: dict
    result_summary: str


class ChatResponse(BaseModel):
    """Structured response consumed by the 3D frontend."""

    session_id: str
    reply_text: str
    avatar_state: AvatarAnimationState = "talking"
    cart: CartSummary
    referenced_products: list[Product] = Field(default_factory=list)
    tool_actions: list[ToolActionLog] = Field(default_factory=list)
    provider_used: str
    speech_id: str | None = None


class CartItemMutationRequest(BaseModel):
    """Direct UI mutation payload for cart adjustments."""

    product_id: str
    quantity: int = Field(default=1, ge=0)
