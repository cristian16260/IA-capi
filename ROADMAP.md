# Roadmap — Avatar IA Capibara Vendedor 3D

> Documento guía del proyecto **Avatar-IA**. Diseñado para construir toda la experiencia 3D, catálogo dual (Excel / Base de Datos), carrito inteligente y audio en español primero, dejando la conexión con la API de IA (**Gemini** u **OpenAI**) desacoplada y lista para activar con solo configurar la API key al final.

---

## Arquitectura general

```text
Usuario (Voz / Texto)
   │
   ▼
[Frontend: React + TypeScript + Three.js (@react-three/fiber)]
   ├── Escenario 3D: Capibara gordito animado (Idle, Listening, Talking, Happy)
   ├── Lip-Sync en tiempo real (Web Audio AnalyserNode + Web Speech API fallback)
   └── Ticket / Carrito en vivo (cantidades, subtotales, total a cobrar, pago)
   │
   ▼ HTTP / WebSocket
[Backend: Python + FastAPI]
   ├── CatalogProvider (intercambiable: Excel .xlsx  <-->  Base de Datos SQL)
   ├── CartService (lógica exacta de carrito, stock y totales por sesión)
   └── AIProvider (interfaz unificada + Tool Calling)
          ├── MockSalesAIProvider (activo ahora para pruebas sin API key)
          ├── GeminiAIProvider (listo para GEMINI_API_KEY)
          └── OpenAIAIProvider (listo para OPENAI_API_KEY)
```

---

## Fases del Plan

### Fase 1 — Base del proyecto y Capibara 3D animado *(En curso / Base inicial)*
- [x] Diseño visual de referencia ([capybara-cartoon-fullbody.jpg](assets/capybara-cartoon-fullbody.jpg)).
- [ ] Estructura monorepo (`backend/` + `frontend/`).
- [ ] Modelo 3D del Capibara construido en Three.js respetando las proporciones gorditas, chaleco, corbata, orejas, párpados y mandíbula articulada.
- [ ] Máquina de estados de animación (`idle`, `listening`, `talking`, `happy`) + *lip-sync* conectado a audio/voz.
- [ ] Soporte opcional para cargar un `.glb` externo en el futuro sin cambiar la lógica de la app.

### Fase 2 — Conector Dual de Catálogo (Excel + Base de Datos) y Carrito
- [ ] Interfaz `CatalogProvider` con soporte configurable vía `.env`:
  - `CATALOG_SOURCE=excel`: lectura directa de `.xlsx` (con archivo de ejemplo incluido).
  - `CATALOG_SOURCE=database`: conexión SQL mediante `SQLAlchemy` (SQLite por defecto, compatible con PostgreSQL/MySQL).
- [ ] Script/endpoint de sincronización Excel → Base de Datos.
- [ ] `CartService`: agregar ítems, ajustar cantidades, quitar ítems, validar stock y calcular totales en el servidor (cero matemáticas delegadas al LLM).

### Fase 3 — Cerebro Vendedor Desacoplado (Listo para Gemini / OpenAI)
- [ ] Contrato común de herramientas (*Function Calling*):
  - `buscar_productos(consulta)`
  - `agregar_al_carrito(producto_id, cantidad)`
  - `actualizar_cantidad_carrito(producto_id, cantidad)`
  - `quitar_del_carrito(producto_id)`
  - `obtener_resumen_carrito()`
  - `confirmar_pedido()`
- [ ] `MockSalesAIProvider` con memoria de productos consultados (entiende referencias como *"2 del segundo y 1 del primero"*, responde precios y guía hasta confirmar/pagar).
- [ ] `GeminiAIProvider` y `OpenAIAIProvider` listos para activarse desde `.env` cuando entregues tu API key.

### Fase 4 — Voz Fluida en Español y Flujo de Pago
- [ ] Modo inicial funcional en navegador: micrófono (`SpeechRecognition` si está disponible) + voz en español (`SpeechSynthesis` / audio stream) sincronizada con la boca del Capibara.
- [ ] Al conectar Gemini / OpenAI: actualizar a audio neuronal en tiempo real (**Gemini Live API** / **OpenAI Realtime API** o **TTS streaming**) con `AnalyserNode` para *lip-sync* exacto.
- [ ] Pantalla de confirmación final del pedido y generación de resumen / QR o enlace de pago.

### Fase 5 — Validación End-to-End y Despliegue
- [ ] Pruebas automatizadas de catálogo (Excel y BD), carrito y flujo conversacional completo.
- [ ] Pruebas con la API real de Gemini/OpenAI usando tu catálogo real.
- [ ] Empaquetado para web o modo tótem/kiosco.
