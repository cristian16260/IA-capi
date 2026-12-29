import { FormEvent, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { Capybara2D } from "./components/Capybara2D";
import { CatalogModal } from "./components/CatalogModal";
import { DevPanel } from "./components/DevPanel";
import { Icon } from "./components/Icons";
import { useSpeechAvatar } from "./hooks/useSpeechAvatar";
import type {
  AvatarAnimationState,
  CartSummary,
  ChatMessage,
  HealthResponse,
  Product,
} from "./types";

// Three.js is heavy, so visitors on the 2D avatar never download it
const Stage3D = lazy(() => import("./components/Stage3D").then((m) => ({ default: m.Stage3D })));

type AvatarMode = "3d" | "2d";

const STATE_LABELS: Record<AvatarAnimationState, string> = {
  idle: "En línea",
  listening: "Te escucho",
  talking: "Hablando",
  happy: "¡Genial!",
};

const QUICK_PROMPTS = ["Muéstrame el catálogo", "¿Cuánto cuesta el peluche?", "¿Cuánto llevo en total?"];

const DEV_TOOLS = new URLSearchParams(window.location.search).has("dev");
const MODE_KEY = "capi-avatar";

/** Last choice wins; otherwise phones and devices without WebGL start with the light 2D avatar. */
function initialMode(): AvatarMode {
  try {
    const saved = localStorage.getItem(MODE_KEY);
    if (saved === "2d" || saved === "3d") return saved;
  } catch {
    // Storage can be blocked; fall through to the default
  }
  if (window.matchMedia("(pointer: coarse)").matches) return "2d";
  return document.createElement("canvas").getContext("webgl2") ? "3d" : "2d";
}

export default function App() {
  const sessionId = useMemo(
    () => `sesion-${Math.random().toString(36).slice(2, 9)}`,
    []
  );

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [catalog, setCatalog] = useState<Product[]>([]);
  const [cart, setCart] = useState<CartSummary>({
    session_id: sessionId,
    items: [],
    total_items: 0,
    total_amount: 0,
    currency_symbol: "S/",
    status: "open",
    order_code: null,
  });
  const [avatarMode, setAvatarMode] = useState<AvatarMode>(initialMode);
  const [avatarState, setAvatarState] = useState<AvatarAnimationState>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      sender: "capi",
      text: "¡Hola! Soy Capi. ¿Qué estás buscando hoy? Puedo mostrarte el catálogo, darte precios y armar tu pedido.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showCatalogModal, setShowCatalogModal] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);

  const sendMessageRef = useRef<(text: string) => void>(() => {});

  const {
    voiceEnabled,
    setVoiceEnabled,
    isListening,
    micSupported,
    sampleMouthEnergy,
    speak,
    toggleListening,
  } = useSpeechAvatar(setAvatarState, (transcript) => {
    sendMessageRef.current(transcript);
  });

  const refreshInitialData = useCallback(async () => {
    try {
      const [h, prods, currentCart] = await Promise.all([
        api.health(),
        api.listCatalog(),
        api.getCart(sessionId),
      ]);
      setHealth(h);
      setCatalog(prods);
      setCart(currentCart);
      setErrorMsg(null);
    } catch (err) {
      console.error(err);
      setErrorMsg("No pudimos conectar con la tienda. Revisa tu conexión e inténtalo de nuevo.");
    }
  }, [sessionId]);

  useEffect(() => {
    void refreshInitialData();
  }, [refreshInitialData]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || busy) return;

      setBusy(true);
      setErrorMsg(null);
      setMessages((prev) => [
        ...prev,
        { id: `u-${Date.now()}`, sender: "user", text: trimmed },
      ]);
      setInput("");

      try {
        const res = await api.sendChat(sessionId, trimmed, voiceEnabled);
        setCart(res.cart);
        setMessages((prev) => [
          ...prev,
          {
            id: `c-${Date.now()}`,
            sender: "capi",
            text: res.reply_text,
            referencedProducts: res.referenced_products,
          },
        ]);
        speak(res.reply_text, res.avatar_state, res.speech_id);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Error procesando mensaje");
        setAvatarState("idle");
      } finally {
        setBusy(false);
      }
    },
    [busy, sessionId, speak, voiceEnabled]
  );

  useEffect(() => {
    sendMessageRef.current = sendMessage;
  }, [sendMessage]);

  const handleCelebrationEnd = useCallback(() => {
    setAvatarState((prev) => (prev === "happy" ? "idle" : prev));
  }, []);

  useEffect(() => {
    const list = messagesRef.current;
    list?.scrollTo({ top: list.scrollHeight });
  }, [messages, busy, cart.items.length, cartOpen]);

  const chooseMode = (mode: AvatarMode) => {
    setAvatarMode(mode);
    try {
      localStorage.setItem(MODE_KEY, mode);
    } catch {
      // Not remembered, but the switch still works
    }
  };

  const closeCatalog = useCallback(() => setShowCatalogModal(false), []);

  const quantities = useMemo(
    () =>
      cart.status === "confirmed"
        ? {}
        : Object.fromEntries(cart.items.map((item) => [item.product_id, item.quantity])),
    [cart]
  );

  const handleAddProduct = async (product: Product) => {
    try {
      // A confirmed order is closed: adding something starts a new one
      if (cart.status === "confirmed") await api.clearCart(sessionId);
      setCart(await api.updateCartItem(sessionId, product.id, (quantities[product.id] ?? 0) + 1));
      setErrorMsg(null);
      setAvatarState("happy");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo agregar el producto");
    }
  };

  const handleClearCart = async () => {
    try {
      setCart(await api.clearCart(sessionId));
      setCartOpen(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo vaciar el pedido");
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  const handleSwitchSource = async (source: "excel" | "database") => {
    try {
      await api.switchCatalogSource(source);
      await refreshInitialData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo cambiar la fuente");
    }
  };

  const handleQtyChange = async (productId: string, nextQty: number) => {
    try {
      const updated = await api.updateCartItem(sessionId, productId, Math.max(0, nextQty));
      setCart(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error actualizando carrito");
    }
  };

  const handleConfirmOrder = async () => {
    try {
      const confirmed = await api.confirmCart(sessionId);
      setCart(confirmed);
      const confirmMsg = `¡Pedido ${confirmed.order_code} confirmado! Tu total es ${confirmed.currency_symbol} ${confirmed.total_amount.toFixed(2)}.`;
      setMessages((prev) => [
        ...prev,
        { id: `c-${Date.now()}`, sender: "capi", text: confirmMsg },
      ]);
      speak(confirmMsg, "happy", confirmed.speech_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo confirmar el pedido");
    }
  };

  const confirmed = cart.status === "confirmed";
  const avatarProps = {
    animationState: avatarState,
    sampleMouthEnergy,
    onCelebrationEnd: handleCelebrationEnd,
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <h1>
          Capi <span>Tu vendedor virtual</span>
        </h1>
        <div className="topbar-actions">
          <button type="button" className="btn-secondary" onClick={() => setShowCatalogModal(true)}>
            <Icon name="bag" size={18} />
            Ver catálogo
          </button>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setVoiceEnabled(!voiceEnabled)}
            aria-pressed={voiceEnabled}
            aria-label={voiceEnabled ? "Silenciar a Capi" : "Activar la voz de Capi"}
            title={voiceEnabled ? "Silenciar a Capi" : "Activar la voz de Capi"}
          >
            <Icon name={voiceEnabled ? "soundOn" : "soundOff"} />
          </button>
        </div>
      </header>

      {DEV_TOOLS && (
        <DevPanel
          health={health}
          onState={setAvatarState}
          onTestVoice={() => speak("¡Hola! Soy Capi. Estoy listo para ayudarte con tu compra.", "idle", "demo")}
          onSwitchSource={(source) => void handleSwitchSource(source)}
        />
      )}

      {errorMsg && (
        <div className="error-banner" role="alert">
          <span>{errorMsg}</span>
          {!health && (
            <button type="button" onClick={() => void refreshInitialData()}>
              Reintentar
            </button>
          )}
          <button type="button" className="icon-btn" onClick={() => setErrorMsg(null)} aria-label="Cerrar aviso">
            <Icon name="close" size={16} />
          </button>
        </div>
      )}

      <main className="main-grid">
        <section className="stage" aria-label="Capi">
          <span className={`state-pill state-${avatarState}`}>{STATE_LABELS[avatarState]}</span>
          <div className="stage-view">
            {avatarMode === "2d" ? (
              <Capybara2D {...avatarProps} />
            ) : (
              <Suspense fallback={<p className="stage-loading">Capi está llegando…</p>}>
                <Stage3D {...avatarProps} />
              </Suspense>
            )}
          </div>
          <div className="segmented stage-mode" role="group" aria-label="Estilo del avatar">
            {(["3d", "2d"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                className={avatarMode === mode ? "active" : ""}
                aria-pressed={avatarMode === mode}
                onClick={() => chooseMode(mode)}
              >
                {mode.toUpperCase()}
              </button>
            ))}
          </div>
        </section>

        <div className="side-column">
          <section className="chat" aria-label="Conversación con Capi">
            <div className="messages-list" ref={messagesRef} aria-live="polite">
              {messages.map((m) => (
                <div key={m.id} className={`msg msg-${m.sender}`}>
                  <p>{m.text}</p>
                  {m.referencedProducts && m.referencedProducts.length > 0 && (
                    <div className="msg-products">
                      {m.referencedProducts.slice(0, 6).map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          disabled={busy}
                          onClick={() => void sendMessage(`Agregar 1 ${p.name}`)}
                          aria-label={`Agregar ${p.name}`}
                        >
                          <span>{p.name}</span>
                          <strong>
                            {cart.currency_symbol} {p.price.toFixed(2)}
                          </strong>
                          <Icon name="plus" size={16} />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {busy && (
                <div className="msg msg-capi typing" aria-label="Capi está escribiendo">
                  <i />
                  <i />
                  <i />
                </div>
              )}
            </div>

            {messages.length === 1 && (
              <div className="quick-prompts">
                {QUICK_PROMPTS.map((prompt) => (
                  <button key={prompt} type="button" disabled={busy} onClick={() => void sendMessage(prompt)}>
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            <form className="chat-form" onSubmit={handleSubmit}>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={isListening ? "Te escucho…" : "Escribe a Capi"}
                aria-label="Mensaje para Capi"
              />
              {micSupported && (
                <button
                  type="button"
                  className={`icon-btn ${isListening ? "recording" : ""}`}
                  onClick={toggleListening}
                  aria-label={isListening ? "Dejar de escuchar" : "Hablar por micrófono"}
                  title={isListening ? "Dejar de escuchar" : "Hablar por micrófono"}
                >
                  <Icon name={isListening ? "stop" : "mic"} />
                </button>
              )}
              <button type="submit" className="icon-btn send" disabled={busy || !input.trim()} aria-label="Enviar">
                <Icon name="send" />
              </button>
            </form>
          </section>

          <section className={`cart ${cartOpen ? "open" : ""}`} aria-label="Tu pedido">
            <button
              type="button"
              className="cart-head"
              onClick={() => setCartOpen((v) => !v)}
              aria-expanded={cartOpen}
            >
              <span className="cart-title">
                Tu pedido
                {cart.total_items > 0 && <b>{cart.total_items}</b>}
              </span>
              <strong>
                {cart.currency_symbol} {cart.total_amount.toFixed(2)}
              </strong>
              <Icon name="chevron" />
            </button>

            <div className="cart-body">
              {cart.items.length === 0 ? (
                <p className="empty">Todavía no hay productos. Pídeselos a Capi o elígelos en el catálogo.</p>
              ) : (
                <>
                  {confirmed && (
                    <p className="order-ok">
                      Pedido <strong>{cart.order_code}</strong> confirmado
                    </p>
                  )}
                  <ul className="cart-items">
                    {cart.items.map((item) => (
                      <li key={item.product_id}>
                        <div>
                          <span className="item-name">{item.name}</span>
                          <small>
                            {cart.currency_symbol} {item.unit_price.toFixed(2)} c/u
                          </small>
                        </div>
                        {confirmed ? (
                          <span className="qty">× {item.quantity}</span>
                        ) : (
                          <div className="stepper">
                            <button
                              type="button"
                              onClick={() => void handleQtyChange(item.product_id, item.quantity - 1)}
                              aria-label={item.quantity === 1 ? `Quitar ${item.name}` : `Restar uno de ${item.name}`}
                            >
                              <Icon name="minus" size={16} />
                            </button>
                            <span>{item.quantity}</span>
                            <button
                              type="button"
                              onClick={() => void handleQtyChange(item.product_id, item.quantity + 1)}
                              aria-label={`Sumar uno de ${item.name}`}
                            >
                              <Icon name="plus" size={16} />
                            </button>
                          </div>
                        )}
                        <strong>
                          {cart.currency_symbol} {item.subtotal.toFixed(2)}
                        </strong>
                      </li>
                    ))}
                  </ul>
                  <div className="cart-actions">
                    {confirmed ? (
                      <button type="button" className="btn-secondary" onClick={() => void handleClearCart()}>
                        Empezar otro pedido
                      </button>
                    ) : (
                      <>
                        <button type="button" className="btn-quiet" onClick={() => void handleClearCart()}>
                          Vaciar
                        </button>
                        <button type="button" className="btn-primary" onClick={() => void handleConfirmOrder()}>
                          Confirmar pedido
                        </button>
                      </>
                    )}
                  </div>
                </>
              )}
            </div>
          </section>
        </div>
      </main>

      {showCatalogModal && (
        <CatalogModal
          products={catalog}
          quantities={quantities}
          currency={cart.currency_symbol}
          onAdd={(p) => void handleAddProduct(p)}
          onClose={closeCatalog}
        />
      )}
    </div>
  );
}
