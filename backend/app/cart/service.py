"""Exact server-side shopping cart and order summary service."""

from dataclasses import dataclass, field
import uuid

from app.catalog.base import CatalogProvider
from app.models import CartItem, CartSummary, Product


@dataclass
class _SessionCartState:
    quantities: dict[str, int] = field(default_factory=dict)
    status: str = "open"
    order_code: str | None = None
    last_discussed_ids: list[str] = field(default_factory=list)


class CartService:
    """Manages per-session carts, stock checks, and exact price calculations."""

    def __init__(self, catalog: CatalogProvider, currency_symbol: str = "S/") -> None:
        self._catalog = catalog
        self._currency_symbol = currency_symbol
        self._sessions: dict[str, _SessionCartState] = {}

    def set_catalog(self, catalog: CatalogProvider) -> None:
        self._catalog = catalog

    def _get_state(self, session_id: str) -> _SessionCartState:
        if session_id not in self._sessions:
            self._sessions[session_id] = _SessionCartState()
        return self._sessions[session_id]

    def record_discussed_products(self, session_id: str, products: list[Product]) -> None:
        state = self._get_state(session_id)
        for prod in products:
            if prod.id in state.last_discussed_ids:
                state.last_discussed_ids.remove(prod.id)
            state.last_discussed_ids.append(prod.id)
        # Keep the most recent 12 products discussed in context
        state.last_discussed_ids = state.last_discussed_ids[-12:]

    def get_discussed_products(self, session_id: str) -> list[Product]:
        state = self._get_state(session_id)
        result: list[Product] = []
        for pid in state.last_discussed_ids:
            prod = self._catalog.get_product(pid)
            if prod:
                result.append(prod)
        return result

    def add_item(self, session_id: str, product_id: str, quantity: int = 1) -> tuple[bool, str, CartSummary]:
        if quantity <= 0:
            return False, "La cantidad debe ser mayor a cero.", self.get_summary(session_id)

        product = self._catalog.get_product(product_id)
        if not product:
            return False, f"No encontré el producto '{product_id}' en el catálogo.", self.get_summary(session_id)

        state = self._get_state(session_id)
        if state.status == "confirmed":
            state.quantities.clear()
            state.status = "open"
            state.order_code = None

        current_qty = state.quantities.get(product.id, 0)
        new_qty = current_qty + quantity
        if new_qty > product.stock:
            return (
                False,
                f"Solo quedan {product.stock} unidades disponibles de {product.name}.",
                self.get_summary(session_id),
            )

        state.quantities[product.id] = new_qty
        summary = self.get_summary(session_id)
        return (
            True,
            f"Agregué {quantity} x {product.name} ({self._currency_symbol} {product.price:.2f} c/u).",
            summary,
        )

    def update_quantity(self, session_id: str, product_id: str, quantity: int) -> tuple[bool, str, CartSummary]:
        product = self._catalog.get_product(product_id)
        if not product:
            return False, f"No encontré el producto '{product_id}'.", self.get_summary(session_id)

        state = self._get_state(session_id)
        if quantity <= 0:
            state.quantities.pop(product.id, None)
            return True, f"Quité {product.name} del carrito.", self.get_summary(session_id)

        if quantity > product.stock:
            return (
                False,
                f"Stock insuficiente para {product.name}: máximo {product.stock} unidades.",
                self.get_summary(session_id),
            )

        state.quantities[product.id] = quantity
        state.status = "open"
        state.order_code = None
        return True, f"Actualicé {product.name} a {quantity} unidades.", self.get_summary(session_id)

    def remove_item(self, session_id: str, product_id: str) -> tuple[bool, str, CartSummary]:
        return self.update_quantity(session_id, product_id, 0)

    def clear(self, session_id: str) -> CartSummary:
        self._sessions[session_id] = _SessionCartState()
        return self.get_summary(session_id)

    def confirm_order(self, session_id: str) -> tuple[bool, str, CartSummary]:
        summary = self.get_summary(session_id)
        if not summary.items:
            return False, "Tu carrito está vacío todavía. ¿Qué producto te gustaría agregar?", summary

        state = self._get_state(session_id)
        state.status = "confirmed"
        state.order_code = f"CAP-{uuid.uuid4().hex[:6].upper()}"
        confirmed_summary = self.get_summary(session_id)
        return (
            True,
            f"¡Pedido {confirmed_summary.order_code} confirmado por {self._currency_symbol} {confirmed_summary.total_amount:.2f}!",
            confirmed_summary,
        )

    def get_summary(self, session_id: str) -> CartSummary:
        state = self._get_state(session_id)
        items: list[CartItem] = []
        total_items = 0
        total_amount = 0.0

        for pid, qty in state.quantities.items():
            product = self._catalog.get_product(pid)
            if not product or qty <= 0:
                continue
            subtotal = round(product.price * qty, 2)
            total_items += qty
            total_amount = round(total_amount + subtotal, 2)
            items.append(
                CartItem(
                    product_id=product.id,
                    sku=product.sku,
                    name=product.name,
                    unit_price=product.price,
                    quantity=qty,
                    subtotal=subtotal,
                )
            )

        return CartSummary(
            session_id=session_id,
            items=items,
            total_items=total_items,
            total_amount=total_amount,
            currency_symbol=self._currency_symbol,
            status="confirmed" if state.status == "confirmed" else "open",
            order_code=state.order_code,
        )
