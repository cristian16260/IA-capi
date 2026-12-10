"""Smart local sales simulator so the 3D avatar, catalog, and cart work before adding an API key."""

import re

from app.ai.base import AIProvider
from app.ai.tools import SalesToolExecutor
from app.catalog.base import normalize_text
from app.models import AvatarAnimationState, ChatResponse, Product, ToolActionLog

_ORDINALS: dict[str, int] = {
    "primero": 0,
    "primera": 0,
    "1ro": 0,
    "segundo": 1,
    "segunda": 1,
    "2do": 1,
    "tercero": 2,
    "tercera": 2,
    "3ro": 2,
    "cuarto": 3,
    "cuarta": 3,
    "4to": 3,
    "quinto": 4,
    "quinta": 4,
    "5to": 4,
    "sexto": 5,
    "sexta": 5,
    "6to": 5,
}

_NUMBER_WORDS: dict[str, int] = {
    "un": 1,
    "uno": 1,
    "una": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
}


class MockSalesAIProvider(AIProvider):
    """Rule-assisted Spanish sales simulator connected to real CatalogProvider and CartService."""

    provider_name = "mock"

    def __init__(self, executor: SalesToolExecutor) -> None:
        self.executor = executor

    async def generate_reply(self, session_id: str, user_message: str) -> ChatResponse:
        norm = normalize_text(user_message)
        action_logs: list[ToolActionLog] = []
        referenced: list[Product] = []
        avatar_state: AvatarAnimationState = "talking"
        sym = self.executor.currency_symbol

        # 1. Confirmation / Checkout intent
        if any(kw in norm for kw in ("confirmar", "confirmo", "pagar", "pasar a pagar", "proceder al pago", "cerrar pedido", "esta bien mi pedido", "si esta bien")):
            res = self.executor.execute(session_id, "confirmar_pedido", {}, action_logs, referenced)
            cart = self.executor.cart.get_summary(session_id)
            if res["ok"]:
                avatar_state = "happy"
                items_txt = ", ".join(f"{i.quantity}x {i.name}" for i in cart.items)
                reply = (
                    f"¡Excelente! Tu pedido {cart.order_code} quedó confirmado ({items_txt}). "
                    f"El monto total a pagar es {sym} {cart.total_amount:.2f}. "
                    "Puedes completar el pago en el ticket de la derecha. ¡Gracias por tu compra!"
                )
            else:
                reply = f"{res['message']} Si quieres, pregúntame por nuestros productos disponibles."
            return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

        # 2. Remove / clear intent
        if any(kw in norm for kw in ("quitar", "elimina", "eliminar", "sacar", "borrar")):
            removed_msgs = self._handle_remove(session_id, norm, action_logs, referenced)
            if removed_msgs:
                cart = self.executor.cart.get_summary(session_id)
                reply = (
                    f"{' '.join(removed_msgs)} Ahora llevas {sym} {cart.total_amount:.2f} en total. "
                    "¿Deseas agregar algo más o confirmamos tu pedido?"
                )
                return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

        # 3. View cart summary intent
        if any(kw in norm for kw in ("carrito", "cuanto llevo", "resumen", "mi pedido", "total")):
            self.executor.execute(session_id, "ver_resumen_carrito", {}, action_logs, referenced)
            cart = self.executor.cart.get_summary(session_id)
            if not cart.items:
                reply = "Tu carrito todavía está vacío. Pregúntame por cualquier producto y con gusto te doy su precio."
            else:
                lines = ", ".join(
                    f"{item.quantity} de {item.name} ({sym} {item.subtotal:.2f})"
                    for item in cart.items
                )
                reply = (
                    f"Hasta ahora llevas: {lines}. El total a cobrar es {sym} {cart.total_amount:.2f}. "
                    "¿Está bien tu pedido para pasar a pagar o deseas añadir algo más?"
                )
            return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

        # 4. Add to cart intent (supports multiple items in one sentence, e.g. "dame 2 de peluche y 1 de taza" or "2 del segundo y 1 del primero")
        if any(kw in norm for kw in ("dame", "quiero", "agrega", "agregar", "añade", "anade", "llevo", "ponme", "comprar")):
            added_results = self._handle_add_requests(session_id, norm, action_logs, referenced)
            if added_results:
                cart = self.executor.cart.get_summary(session_id)
                avatar_state = "happy"
                ok_msgs = [msg for ok, msg in added_results if ok]
                err_msgs = [msg for ok, msg in added_results if not ok]
                parts: list[str] = []
                if ok_msgs:
                    parts.append("¡Listo! " + " ".join(ok_msgs))
                if err_msgs:
                    parts.append(" ".join(err_msgs))
                parts.append(
                    f"En total llevas {cart.total_items} unidad(es) por {sym} {cart.total_amount:.2f}. "
                    "¿Está bien tu pedido o deseas agregar algo más?"
                )
                return self._build_response(session_id, " ".join(parts), avatar_state, referenced, action_logs)

        # 5. Greeting or general catalog listing
        if any(kw in norm for kw in ("hola", "buenos dias", "buenas tardes", "buenas noches")) and len(norm.split()) <= 5:
            res = self.executor.execute(session_id, "buscar_productos", {"consulta": ""}, action_logs, referenced)
            names = ", ".join(f"{p['name']} ({sym} {p['price']:.2f})" for p in res["products"][:4])
            reply = (
                f"¡Hola! Soy Capi, tu asistente de ventas. Tengo productos como {names}, y más. "
                "¿Qué producto te interesa consultar hoy?"
            )
            return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

        if any(kw in norm for kw in ("catalogo", "productos", "que tienes", "que venden", "lista", "mostrar")):
            res = self.executor.execute(session_id, "buscar_productos", {"consulta": ""}, action_logs, referenced)
            prods = res["products"]
            listing = "; ".join(f"{p['id']}: {p['name']} a {sym} {p['price']:.2f}" for p in prods)
            reply = (
                f"Aquí tienes nuestro catálogo disponible: {listing}. "
                "¿Cuál te llama la atención o cuántos deseas agregar?"
            )
            return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

        # 6. Product / price inquiry
        query = self._extract_search_query(norm)
        res = self.executor.execute(session_id, "buscar_productos", {"consulta": query}, action_logs, referenced)
        found = res["products"]
        if found:
            if len(found) == 1:
                p = found[0]
                reply = (
                    f"El {p['name']} ({p['id']}) cuesta {sym} {p['price']:.2f} y tenemos {p['stock']} disponibles. "
                    f"{p['description']} ¿Quieres que agregue alguno al carrito o tienes otra pregunta?"
                )
            else:
                summary_list = "; ".join(
                    f"{p['name']} ({p['id']}) a {sym} {p['price']:.2f}" for p in found[:4]
                )
                reply = (
                    f"Encontré estas opciones: {summary_list}. "
                    "¿Cuál te gustaría agregar o quieres consultar más detalles?"
                )
        else:
            reply = (
                f"No encontré '{query}' en nuestro catálogo actual. "
                "Si quieres, dime 'ver catálogo' para mostrarte todos los productos disponibles."
            )
        return self._build_response(session_id, reply, avatar_state, referenced, action_logs)

    def _extract_search_query(self, norm: str) -> str:
        stop_words = {
            "cuanto", "cuesta", "esta", "vale", "precio", "tienes", "tienen", "hay",
            "sobre", "del", "de", "la", "el", "los", "las", "un", "una", "me", "puedes",
            "decir", "busco", "info", "informacion", "producto", "productos", "y", "o",
        }
        tokens = [t for t in re.findall(r"[a-z0-9]+", norm) if t not in stop_words]
        return " ".join(tokens)

    def _handle_add_requests(
        self,
        session_id: str,
        norm: str,
        action_logs: list[ToolActionLog],
        referenced: list[Product],
    ) -> list[tuple[bool, str]]:
        clauses = re.split(r"\s+(?:y|e|,)\s+", norm)
        results: list[tuple[bool, str]] = []
        discussed = self.executor.cart.get_discussed_products(session_id)
        all_products = self.executor.catalog.list_products()

        for clause in clauses:
            qty = self._extract_quantity(clause)
            matched = self._match_product_in_clause(clause, discussed, all_products)
            if matched:
                if all(p.id != matched.id for p in referenced):
                    referenced.append(matched)
                res = self.executor.execute(
                    session_id,
                    "agregar_al_carrito",
                    {"producto_id": matched.id, "cantidad": qty},
                    action_logs,
                    referenced,
                )
                results.append((bool(res["ok"]), str(res["message"])))
        return results

    def _handle_remove(
        self,
        session_id: str,
        norm: str,
        action_logs: list[ToolActionLog],
        referenced: list[Product],
    ) -> list[str]:
        discussed = self.executor.cart.get_discussed_products(session_id)
        all_products = self.executor.catalog.list_products()
        matched = self._match_product_in_clause(norm, discussed, all_products)
        if not matched:
            return []
        res = self.executor.execute(
            session_id,
            "quitar_del_carrito",
            {"producto_id": matched.id},
            action_logs,
            referenced,
        )
        return [str(res["message"])]

    @staticmethod
    def _extract_quantity(clause: str) -> int:
        # Ignore ordinal tokens like "1ro", "2do" when reading quantities
        cleaned = re.sub(r"\b\d+(?:ro|do|to)\b", "", clause)
        num_match = re.search(r"\b(\d+)\b", cleaned)
        if num_match:
            return max(1, int(num_match.group(1)))
        for word, val in _NUMBER_WORDS.items():
            if re.search(rf"\b{word}\b", cleaned):
                return val
        return 1

    @staticmethod
    def _match_product_in_clause(
        clause: str,
        discussed: list[Product],
        all_products: list[Product],
    ) -> Product | None:
        # 1. Explicit ID or SKU match (e.g. P001, CAP-002)
        for prod in all_products:
            if normalize_text(prod.id) in clause or normalize_text(prod.sku) in clause:
                return prod

        # 2. Ordinal reference from recently discussed products ("el primero", "del segundo")
        for ord_word, idx in _ORDINALS.items():
            if re.search(rf"\b{ord_word}\b", clause) and idx < len(discussed):
                return discussed[idx]

        # 3. Best keyword overlap against catalog names
        best_prod: Product | None = None
        best_score = 0
        clause_tokens = set(re.findall(r"[a-z0-9]+", clause)) - {
            "dame", "quiero", "agrega", "agregar", "anade", "añade", "de", "del",
            "la", "el", "los", "las", "un", "una", "uno", "dos", "tres", "producto",
        }
        for prod in all_products:
            name_tokens = set(re.findall(r"[a-z0-9]+", normalize_text(prod.name))) - {"capibara"}
            overlap = len(clause_tokens & name_tokens)
            if overlap > best_score:
                best_score = overlap
                best_prod = prod
        return best_prod if best_score > 0 else None

    def _build_response(
        self,
        session_id: str,
        reply: str,
        avatar_state: AvatarAnimationState,
        referenced: list[Product],
        action_logs: list[ToolActionLog],
    ) -> ChatResponse:
        cart = self.executor.cart.get_summary(session_id)
        return ChatResponse(
            session_id=session_id,
            reply_text=reply,
            avatar_state=avatar_state,
            cart=cart,
            referenced_products=referenced,
            tool_actions=action_logs,
            provider_used=self.provider_name,
        )
