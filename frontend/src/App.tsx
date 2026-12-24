import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { Stage3D, type AvatarMode } from "./components/Stage3D";
import { useSpeechAvatar } from "./hooks/useSpeechAvatar";
import type {
  AvatarAnimationState,
  CartSummary,
  ChatMessage,
  HealthResponse,
  Product,
} from "./types";

const STATE_LABELS: Record<AvatarAnimationState, string> = {
  idle: "En espera",
  listening: "Escuchando...",
  talking: "Hablando",
  happy: "¡Pedido listo!",
};

const QUICK_PROMPTS = [
  "Muéstrame el catálogo",
  "¿Cuánto cuesta el peluche y el termo?",
  "Dame 2 del segundo y 1 del primero",
  "¿Cuánto llevo en total?",
  "Sí, confirmar y pagar",
];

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
  const [avatarMode, setAvatarMode] = useState<AvatarMode>("3d");
  const [avatarState, setAvatarState] = useState<AvatarAnimationState>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      sender: "capi",
      text: "¡Hola! Soy Capi, tu vendedor virtual. Pregúntame por cualquier producto o pídeme ver el catálogo.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showCatalogModal, setShowCatalogModal] = useState(false);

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
      setErrorMsg(
        err instanceof Error
          ? `No se pudo conectar con el backend (${err.message}).`
          : "Error de conexión con el backend."
      );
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
        const res = await api.sendChat(sessionId, trimmed);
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
        speak(res.reply_text, res.avatar_state);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Error procesando mensaje");
        setAvatarState("idle");
      } finally {
        setBusy(false);
      }
    },
    [busy, sessionId, speak]
  );

  useEffect(() => {
    sendMessageRef.current = sendMessage;
  }, [sendMessage]);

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
      const confirmMsg = `¡Pedido ${confirmed.order_code} confirmado! Tu total a pagar es ${confirmed.currency_symbol} ${confirmed.total_amount.toFixed(2)}.`;
      setMessages((prev) => [
        ...prev,
        { id: `c-${Date.now()}`, sender: "capi", text: confirmMsg },
      ]);
      speak(confirmMsg, "happy");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo confirmar el pedido");
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" />
          <div>
            <h1>Capi — Vendedor Virtual 3D</h1>
            <p className="subtitle">
              Catálogo conectado ({health?.catalog_source === "database" ? "Base de Datos SQL" : "Excel .xlsx"}) ·{" "}
              {health ? `${health.product_count} productos` : "Cargando..."} · IA:{" "}
              <strong>{health?.ai_provider ?? "mock"}</strong>
            </p>
          </div>
        </div>

        <div className="topbar-controls">
          <div className="segmented">
            <button
              type="button"
              className={health?.catalog_source === "excel" ? "active" : ""}
              onClick={() => void handleSwitchSource("excel")}
            >
              Excel
            </button>
            <button
              type="button"
              className={health?.catalog_source === "database" ? "active" : ""}
              onClick={() => void handleSwitchSource("database")}
            >
              Base de Datos
            </button>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setShowCatalogModal(true)}
          >
            Ver Catálogo
          </button>
          <button
            type="button"
            className={`btn-secondary ${voiceEnabled ? "voice-on" : ""}`}
            onClick={() => setVoiceEnabled((v) => !v)}
          >
            {voiceEnabled ? "Voz: ON" : "Voz: OFF"}
          </button>
        </div>
      </header>

      {errorMsg && <div className="error-banner">{errorMsg}</div>}

      <main className="main-grid">
        {/* === LEFT: AVATAR STAGE === */}
        <section className="stage-card">
          <div className="stage-overlay-top">
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <span className={`state-pill state-${avatarState}`}>
                {STATE_LABELS[avatarState]}
              </span>
              <div className="segmented" style={{ background: "rgba(255,255,255,0.88)" }}>
                <button
                  type="button"
                  className={avatarMode === "3d" ? "active" : ""}
                  onClick={() => setAvatarMode("3d")}
                >
                  3D Blender
                </button>
                <button
                  type="button"
                  className={avatarMode === "25d" ? "active" : ""}
                  onClick={() => setAvatarMode("25d")}
                >
                  2.5D
                </button>
              </div>
            </div>
            <div className="anim-test-group">
              <button type="button" onClick={() => setAvatarState("idle")}>
                Reposo
              </button>
              <button type="button" onClick={() => setAvatarState("listening")}>
                Escuchar
              </button>
              <button type="button" onClick={() => speak("¡Hola! Estoy listo para ayudarte con tu compra.", "idle")}>
                Probar Voz
              </button>
              <button type="button" onClick={() => setAvatarState("happy")}>
                Celebrar
              </button>
            </div>
          </div>

          <div className="canvas-wrapper">
            <Stage3D
              mode={avatarMode}
              animationState={avatarState}
              sampleMouthEnergy={sampleMouthEnergy}
            />
          </div>

          <div className="stage-hint">
            {avatarMode === "25d"
              ? "Modo 2.5D animado sobre la ilustración original · Mueve el mouse para parallax"
              : "Arrastra para rotar al Capibara 3D · Rueda del mouse para acercar"}
          </div>
        </section>

        {/* === RIGHT: CHAT + LIVE CART === */}
        <section className="side-column">
          <div className="chat-card">
            <div className="card-header">
              <h2>Conversación con Capi</h2>
            </div>

            <div className="messages-list">
              {messages.map((m) => (
                <div key={m.id} className={`msg-bubble msg-${m.sender}`}>
                  <p>{m.text}</p>
                  {m.referencedProducts && m.referencedProducts.length > 0 && (
                    <div className="mini-products">
                      {m.referencedProducts.slice(0, 4).map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          className="mini-prod-chip"
                          onClick={() => void sendMessage(`Agregar 1 ${p.name}`)}
                          title="Clic para agregar 1 al carrito"
                        >
                          + {p.name} ({cart.currency_symbol} {p.price.toFixed(2)})
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="quick-prompts">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="chip-btn"
                  disabled={busy}
                  onClick={() => void sendMessage(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>

            <form className="chat-form" onSubmit={handleSubmit}>
              {micSupported && (
                <button
                  type="button"
                  className={`btn-mic ${isListening ? "listening" : ""}`}
                  onClick={toggleListening}
                  title="Hablar por micrófono"
                >
                  {isListening ? "Detener" : "Hablar"}
                </button>
              )}
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Pregúntale precios o pídele productos..."
                disabled={busy}
              />
              <button type="submit" className="btn-primary" disabled={busy || !input.trim()}>
                {busy ? "..." : "Enviar"}
              </button>
            </form>
          </div>

          <div className="cart-card">
            <div className="card-header">
              <h2>Ticket de Pedido</h2>
              <span className={`order-status status-${cart.status}`}>
                {cart.status === "confirmed" ? `Confirmado ${cart.order_code}` : "Abierto"}
              </span>
            </div>

            {cart.items.length === 0 ? (
              <p className="empty-cart">
                Aún no hay productos en el pedido. Pídele a Capi que agregue lo que elijas.
              </p>
            ) : (
              <div className="cart-items">
                {cart.items.map((item) => (
                  <div key={item.product_id} className="cart-row">
                    <div className="cart-item-info">
                      <strong>{item.name}</strong>
                      <span>
                        {cart.currency_symbol} {item.unit_price.toFixed(2)} c/u
                      </span>
                    </div>
                    <div className="cart-qty-controls">
                      <button
                        type="button"
                        onClick={() => void handleQtyChange(item.product_id, item.quantity - 1)}
                      >
                        -
                      </button>
                      <span>{item.quantity}</span>
                      <button
                        type="button"
                        onClick={() => void handleQtyChange(item.product_id, item.quantity + 1)}
                      >
                        +
                      </button>
                    </div>
                    <div className="cart-subtotal">
                      {cart.currency_symbol} {item.subtotal.toFixed(2)}
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="cart-footer">
              <div className="cart-total-row">
                <span>Total a cobrar ({cart.total_items} u.):</span>
                <strong>
                  {cart.currency_symbol} {cart.total_amount.toFixed(2)}
                </strong>
              </div>
              <div className="cart-actions">
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={cart.items.length === 0}
                  onClick={async () => setCart(await api.clearCart(sessionId))}
                >
                  Vaciar
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={cart.items.length === 0 || cart.status === "confirmed"}
                  onClick={() => void handleConfirmOrder()}
                >
                  {cart.status === "confirmed" ? "Listo para Pagar" : "Confirmar y Pagar"}
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>

      {showCatalogModal && (
        <div className="modal-backdrop" onClick={() => setShowCatalogModal(false)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h2>Catálogo Activo ({health?.catalog_source})</h2>
              <button type="button" className="btn-secondary" onClick={() => setShowCatalogModal(false)}>
                Cerrar
              </button>
            </div>
            <div className="catalog-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Código</th>
                    <th>Producto</th>
                    <th>Categoría</th>
                    <th>Precio</th>
                    <th>Stock</th>
                  </tr>
                </thead>
                <tbody>
                  {catalog.map((p) => (
                    <tr key={p.id}>
                      <td>{p.id}</td>
                      <td>
                        <strong>{p.name}</strong>
                        <div className="table-desc">{p.description}</div>
                      </td>
                      <td>{p.category}</td>
                      <td>
                        {cart.currency_symbol} {p.price.toFixed(2)}
                      </td>
                      <td>{p.stock}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
