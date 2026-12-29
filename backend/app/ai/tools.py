"""Canonical sales tools, prompt, and executor shared by all AI providers."""

import json
import re
from typing import Any

from app.cart.service import CartService
from app.catalog.base import CatalogProvider, normalize_text
from app.models import Product, ToolActionLog

SALES_SYSTEM_PROMPT = """Eres "Capi", un amable, simpático y carismático vendedor virtual con forma de capibara 3D.
REGLAS ESTRICTAS:
1. Responde SIEMPRE en español natural, cercano y conciso (máximo 2 a 4 oraciones cortas para que suene fluido en audio).
2. NUNCA inventes productos, precios, descuentos ni stock. Usa exclusivamente las herramientas de catálogo y carrito.
3. Si el producto o dato no existe en el catálogo, dilo honestamente y ofrece productos similares que sí existan.
4. Cuando el cliente consulte por varios productos, recuérdalos en la conversación para entender frases como "dame 2 del segundo y 1 del primero".
5. Después de responder una duda o agregar productos, guía amablemente al cliente: pregúntale si desea agregar ese producto, consultar otro, o si desea confirmar su pedido.
6. Al validar el pedido, menciona el resumen claro de los productos, cantidades y el monto total exacto a cobrar, preguntando si está todo bien para confirmarlo o si desea añadir algo más.
7. Aquí solo se registra el pedido: no se cobra. No pidas datos de pago ni digas que el pago se hizo.
8. Tu respuesta se lee en voz alta: escribe texto corrido, sin asteriscos, listas ni emojis. Los precios, cantidades y códigos van siempre en cifras y copiados tal cual (S/ 65.00, CAP-1A2B3C).
9. Nunca respondas "déjame buscar" ni afirmes que hay algo que no aparece en el catálogo.
10. "El primero", "el segundo", etc. se refieren al orden en que TÚ nombraste los productos en tu último mensaje, nunca al orden del catálogo.
11. Nunca digas los id (P001) ni los sku (CAP-001) de los productos."""

# Up to this size the whole catalog travels in the prompt, which saves a slow search round trip
MAX_INLINE_PRODUCTS = 40

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "buscar_productos",
        "description": "Busca productos en el catálogo (Excel o Base de Datos) por nombre, categoría, código o descripción.",
        "parameters": {
            "type": "object",
            "properties": {
                "consulta": {
                    "type": "string",
                    "description": "Texto de búsqueda, nombre del producto, categoría o código. Dejar vacío para listar los principales.",
                }
            },
            "required": ["consulta"],
        },
    },
    {
        "name": "agregar_al_carrito",
        "description": "Agrega una cantidad específica de un producto al carrito del cliente.",
        "parameters": {
            "type": "object",
            "properties": {
                "producto_id": {"type": "string", "description": "ID o SKU exacto del producto (ej. P001)."},
                "cantidad": {"type": "integer", "description": "Cantidad de unidades a agregar (entero >= 1)."},
            },
            "required": ["producto_id", "cantidad"],
        },
    },
    {
        "name": "actualizar_cantidad_carrito",
        "description": "Cambia la cantidad exacta de un producto ya agregado en el carrito (0 para quitarlo).",
        "parameters": {
            "type": "object",
            "properties": {
                "producto_id": {"type": "string", "description": "ID o SKU exacto del producto."},
                "cantidad": {"type": "integer", "description": "Nueva cantidad deseada."},
            },
            "required": ["producto_id", "cantidad"],
        },
    },
    {
        "name": "quitar_del_carrito",
        "description": "Elimina un producto del carrito del cliente.",
        "parameters": {
            "type": "object",
            "properties": {
                "producto_id": {"type": "string", "description": "ID o SKU del producto a eliminar."},
            },
            "required": ["producto_id"],
        },
    },
    {
        "name": "ver_resumen_carrito",
        "description": "Obtiene los productos actuales del carrito, subtotales y monto total exacto a cobrar.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "confirmar_pedido",
        "description": "Confirma el pedido actual cuando el cliente aprueba su resumen.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
]


class SalesToolExecutor:
    """Executes tool calls against the active CatalogProvider and CartService."""

    def __init__(self, catalog: CatalogProvider, cart: CartService, currency_symbol: str = "S/") -> None:
        self.catalog = catalog
        self.cart = cart
        self.currency_symbol = currency_symbol

    def _catalog_fits(self) -> bool:
        return len(self.catalog.list_products()) <= MAX_INLINE_PRODUCTS

    def system_prompt(self) -> str:
        """Sales rules plus, for small stores, the live catalog."""
        if not self._catalog_fits():
            return (
                f"{SALES_SYSTEM_PROMPT}\n12. Antes de hablar de cualquier producto, "
                "usa buscar_productos en ese mismo turno."
            )
        rows = "\n".join(
            f"{p.id} | {p.name} | {p.category} | {self.currency_symbol} {p.price:.2f} | "
            f"stock {p.stock} | {p.description}"
            for p in self.catalog.list_products()
        )
        return (
            f"{SALES_SYSTEM_PROMPT}\n\nCATÁLOGO COMPLETO Y ACTUAL "
            f"(id | nombre | categoría | precio | stock | descripción):\n{rows}"
        )

    def tool_definitions(self) -> list[dict[str, Any]]:
        if not self._catalog_fits():
            return TOOL_DEFINITIONS
        return [tool for tool in TOOL_DEFINITIONS if tool["name"] != "buscar_productos"]

    def products_mentioned(self, reply: str, searched: list[Product]) -> list[Product]:
        """Products to show under a reply: the ones it names, in that order."""
        said = re.findall(r"[a-z0-9]+", normalize_text(reply))
        products = self.catalog.list_products()
        names = [set(re.findall(r"[a-z0-9]+", normalize_text(p.name))) for p in products]
        # Words in every name ("capibara") identify nothing; the rest must all be said
        common = set.intersection(*names) if len(names) > 1 else set()
        named = [
            (min(said.index(word) for word in words), p)
            for p, words in zip(products, (n - common for n in names))
            if words and words <= set(said)
        ]
        found = [p for _, p in sorted(named, key=lambda n: n[0])]
        return found or searched

    def confirmation_reply(self, session_id: str) -> str:
        """Exact goodbye for a confirmed order, so its code and total never depend on the AI."""
        cart = self.cart.get_summary(session_id)
        items = ", ".join(f"{i.quantity} {i.name}" for i in cart.items)
        return (
            f"¡Listo! Tu pedido quedó confirmado con el código {cart.order_code}: {items}. "
            f"El total es {self.currency_symbol} {cart.total_amount:.2f}. ¡Muchas gracias por tu compra!"
        )

    def execute(
        self,
        session_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        action_logs: list[ToolActionLog],
        referenced_products: list[Product],
    ) -> dict[str, Any]:
        """Execute one tool call and return JSON-serializable result for the LLM."""
        if tool_name == "buscar_productos":
            query = str(arguments.get("consulta", "")).strip()
            found = self.catalog.search_products(query, limit=6)
            if found:
                self.cart.record_discussed_products(session_id, found)
                for p in found:
                    if all(existing.id != p.id for existing in referenced_products):
                        referenced_products.append(p)
            result = {
                "ok": True,
                "count": len(found),
                "currency": self.currency_symbol,
                "products": [p.model_dump() for p in found],
            }
            if not found:
                # Lets the model offer real alternatives instead of guessing what is sold
                result["productos_que_si_vendemos"] = [p.name for p in self.catalog.list_products()[:30]]
            summary = f"{len(found)} producto(s) encontrado(s) para '{query or 'todos'}'"

        elif tool_name == "agregar_al_carrito":
            pid = str(arguments.get("producto_id", "")).strip()
            qty = int(arguments.get("cantidad", 1))
            ok, msg, cart_summary = self.cart.add_item(session_id, pid, qty)
            result = {"ok": ok, "message": msg, "cart": cart_summary.model_dump()}
            summary = msg

        elif tool_name == "actualizar_cantidad_carrito":
            pid = str(arguments.get("producto_id", "")).strip()
            qty = int(arguments.get("cantidad", 1))
            ok, msg, cart_summary = self.cart.update_quantity(session_id, pid, qty)
            result = {"ok": ok, "message": msg, "cart": cart_summary.model_dump()}
            summary = msg

        elif tool_name == "quitar_del_carrito":
            pid = str(arguments.get("producto_id", "")).strip()
            ok, msg, cart_summary = self.cart.remove_item(session_id, pid)
            result = {"ok": ok, "message": msg, "cart": cart_summary.model_dump()}
            summary = msg

        elif tool_name == "ver_resumen_carrito":
            cart_summary = self.cart.get_summary(session_id)
            result = {"ok": True, "cart": cart_summary.model_dump()}
            summary = f"{cart_summary.total_items} ítems, total {self.currency_symbol} {cart_summary.total_amount:.2f}"

        elif tool_name == "confirmar_pedido":
            ok, msg, cart_summary = self.cart.confirm_order(session_id)
            result = {"ok": ok, "message": msg, "cart": cart_summary.model_dump()}
            summary = msg

        else:
            result = {"ok": False, "error": f"Herramienta desconocida: {tool_name}"}
            summary = f"Error: herramienta {tool_name}"

        action_logs.append(
            ToolActionLog(tool=tool_name, arguments=arguments, result_summary=summary)
        )
        return result

    @staticmethod
    def to_json(payload: dict[str, Any]) -> str:
        return json.dumps(payload, ensure_ascii=False)
