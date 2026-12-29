"""OpenAI API provider (ready to activate by setting OPENAI_API_KEY and AI_PROVIDER=openai)."""

import json
from typing import Any

from openai import OpenAI

from app.ai.base import AIProvider
from app.ai.tools import SalesToolExecutor
from app.models import AvatarAnimationState, ChatResponse, Product, ToolActionLog


class OpenAIAIProvider(AIProvider):
    """Conversational sales agent powered by OpenAI Tool Calling."""

    provider_name = "openai"

    def __init__(self, api_key: str, model: str, executor: SalesToolExecutor) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY es obligatoria para usar AI_PROVIDER=openai.")
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.executor = executor
        self._histories: dict[str, list[dict[str, Any]]] = {}

    def _openai_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["parameters"],
                },
            }
            for tool in self.executor.tool_definitions()
        ]

    async def generate_reply(self, session_id: str, user_message: str) -> ChatResponse:
        history = self._histories.setdefault(
            session_id, [{"role": "system", "content": ""}]
        )
        history[0]["content"] = self.executor.system_prompt()
        history.append({"role": "user", "content": user_message})

        action_logs: list[ToolActionLog] = []
        referenced: list[Product] = []
        reply_text = "No pude generar una respuesta en este momento."

        for _ in range(6):
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=history,
                tools=self._openai_tools(),
                temperature=0.2,
            )
            msg = completion.choices[0].message
            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content or "",
            }
            if msg.tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            history.append(assistant_entry)

            if not msg.tool_calls:
                reply_text = msg.content or reply_text
                break

            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                result = self.executor.execute(
                    session_id, tc.function.name, args, action_logs, referenced
                )
                history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": self.executor.to_json(result),
                    }
                )

        # Keep system message + last 24 messages
        if len(history) > 25:
            self._histories[session_id] = [history[0], *history[-24:]]

        cart = self.executor.cart.get_summary(session_id)
        avatar_state: AvatarAnimationState = (
            "happy"
            if any(log.tool in ("agregar_al_carrito", "confirmar_pedido") for log in action_logs)
            else "talking"
        )
        return ChatResponse(
            session_id=session_id,
            reply_text=reply_text,
            avatar_state=avatar_state,
            cart=cart,
            referenced_products=self.executor.products_mentioned(reply_text, referenced),
            tool_actions=action_logs,
            provider_used=self.provider_name,
        )
