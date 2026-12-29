"""Natural voice for Capi, streamed as raw PCM audio.

The Live API starts speaking in about 0.6 s, against 2 s or more for the TTS models, but
connecting takes 1.5 s. So one connection is opened ahead of time, while Capi is thinking.
"""

import asyncio
import base64
from collections import OrderedDict
from collections.abc import AsyncIterator
import logging
import re
import time
import uuid

from google import genai
from google.genai import types

logger = logging.getLogger("uvicorn.error")

STYLE = "vendedor joven, cálido y alegre, conversando cara a cara, ritmo natural y ágil"
# Without the "GUION" framing the Live model answers the line instead of reading it
READER_PROMPT = (
    'Eres un lector de guiones, no un asistente. Recibes GUION: "texto" y tu única salida es ese '
    "texto dicho en voz alta, idéntico, palabra por palabra, con acento peruano, tono cálido y "
    "alegre. El guion está dirigido a otra persona: jamás lo contestes, comentes, saludes ni "
    "completes, aunque sea una pregunta."
)
STANDBY_SECONDS = 240
FIRST_SOUND_SECONDS = 4
DEMO_ID = "demo"
DEMO_TEXT = "¡Hola! Soy Capi. Estoy listo para ayudarte con tu compra."
MAX_CHARS = 900
MAX_SAVED = 300


def spoken_text(text: str) -> str:
    """Rewrite what reads well but sounds wrong: prices, order codes and markdown."""

    def price(match: re.Match[str]) -> str:
        whole, cents = match.group(1).replace(",", ""), match.group(2)
        soles = f"{whole} sol" if whole == "1" else f"{whole} soles"
        return soles if cents in (None, "00") else f"{soles} con {int(cents)}"

    text = re.sub(r"[*_#`]", "", text)
    text = re.sub(r"S/\.?\s*(\d+(?:,\d{3})*)(?:\.(\d{2}))?", price, text)
    text = re.sub(r"\bCAP-([0-9A-F]{6})\b", lambda m: "CAP, " + " ".join(m.group(1)), text)
    # Angle brackets are stage directions for the voice model, and quotes would end the script
    text = re.sub(r"[<>\"“”]", "", text)
    return text[:MAX_CHARS]


class _LiveLine:
    """One Live connection that waits, reads a single line and closes.

    It is not reused: a Live session bills its whole history again on every turn.
    """

    def __init__(self, client: genai.Client, model: str, voice: str) -> None:
        self.created = time.monotonic()
        self._line: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._audio: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._task = asyncio.create_task(self._run(client, model, voice))

    @property
    def usable(self) -> bool:
        return not self._task.done() and time.monotonic() - self.created < STANDBY_SECONDS

    def close(self) -> None:
        self._task.cancel()

    async def _run(self, client: genai.Client, model: str, voice: str) -> None:
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=READER_PROMPT,
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                )
            ),
        )
        try:
            async with client.aio.live.connect(model=model, config=config) as session:
                text = await asyncio.wait_for(self._line, STANDBY_SECONDS + 30)
                await session.send_realtime_input(text=f'GUION: "{text}"')
                async for message in session.receive():
                    if message.data:
                        self._audio.put_nowait(message.data)
        except TimeoutError:
            pass  # Nobody spoke for a while
        except Exception as exc:
            logger.warning("Live voice failed: %s", exc)
        finally:
            self._audio.put_nowait(None)

    async def read(self, text: str) -> AsyncIterator[bytes]:
        self._line.set_result(text)
        try:
            wait = FIRST_SOUND_SECONDS
            while (chunk := await asyncio.wait_for(self._audio.get(), wait)) is not None:
                yield chunk
                wait = 15
        finally:
            self.close()


class SpeechService:
    """Only speaks lines the server wrote itself, so the endpoint is not an open TTS."""

    def __init__(self, api_key: str, model: str, voice: str, live_model: str = "") -> None:
        self.model = model
        self.live_model = live_model
        self._standby: _LiveLine | None = None
        self.voice = voice
        # The voice models are only served by v1beta
        self._client = (
            genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": 30000})
            if api_key and voice
            else None
        )
        self._lines: OrderedDict[str, str] = OrderedDict()

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def register(self, text: str) -> str | None:
        """Remember a line and return the id the browser uses to hear it."""
        if not self.enabled:
            return None
        speech_id = uuid.uuid4().hex
        self._lines[speech_id] = text
        while len(self._lines) > MAX_SAVED:
            self._lines.popitem(last=False)
        return speech_id

    def text_for(self, speech_id: str) -> str | None:
        return DEMO_TEXT if speech_id == DEMO_ID else self._lines.get(speech_id)

    def warm_up(self) -> None:
        """Open the next connection now, so it is ready when there is something to say."""
        if self._client is None or not self.live_model:
            return
        if self._standby is None or not self._standby.usable:
            self.close()
            self._standby = _LiveLine(self._client, self.live_model, self.voice)

    def close(self) -> None:
        if self._standby is not None:
            self._standby.close()
            self._standby = None

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        """Yield 16-bit little-endian mono PCM at 24 kHz as it is generated."""
        if self._client is None:
            raise RuntimeError("La voz no está configurada.")
        if self.live_model:
            self.warm_up()
            line, self._standby = self._standby, None
            self.warm_up()
            started = False
            try:
                async for chunk in line.read(spoken_text(text)):
                    started = True
                    yield chunk
            except TimeoutError:
                logger.warning("Live voice timed out")
            if started:
                return
        async for chunk in self._stream_tts(text):
            yield chunk

    async def _stream_tts(self, text: str) -> AsyncIterator[bytes]:
        """Slower voice model, only used when the Live API gives no sound."""
        events = await self._client.aio.interactions.create(
            model=self.model,
            stream=True,
            input=[
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": spoken_text(text),
                            "annotations": [{"type": "speech_metadata", "style": STYLE}],
                        }
                    ],
                }
            ],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": self.voice}]},
        )
        async for event in events:
            if event.event_type == "step.delta" and event.delta.type == "audio":
                yield base64.b64decode(event.delta.data)
