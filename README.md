# Capi — Vendedor Virtual IA (Avatar 2D / 3D)

Asistente de ventas conversacional con rostro de **capibara** diseñado para atender clientes en español (texto y voz), responder **únicamente con información real del catálogo** (sin alucinaciones ni precios inventados), gestionar múltiples productos y cantidades en un carrito de compras por sesión y guiar al usuario hasta confirmar su pedido y el monto total a cobrar.

> El proyecto está construido de forma modular para probar toda la experiencia visual, de catálogo y de carrito **sin necesidad de una API key de pago desde el día 1** (`AI_PROVIDER=mock`), dejando listos los conectores para activar **Google Gemini** u **OpenAI** en cuanto se configure la clave en `.env`.

---

## Qué buscamos resolver

1. **Vendedor virtual con presencia visual y voz en español:**
   Un personaje amigable de capibara que cobra vida en pantalla con respiración, parpadeo, seguimiento al puntero, gestos según estado (`idle`, `listening`, `talking`, `happy`) y sincronización labial (*lip-sync*).
2. **Respuestas estrictas basadas en catálogo real (Excel o Base de Datos):**
   En lugar de depender solo de texto libre donde un modelo de IA puede equivocarse al sumar precios, las consultas, precios, stock y cálculos del carrito se ejecutan mediante **herramientas reales en backend** (*Function Calling*).
3. **Conversación fluida de compra paso a paso:**
   Soporta consultas de varios productos, selección parcial con cantidades específicas (por ejemplo *"dame 2 del segundo y 1 del primero"*), validación de stock, resumen del total acumulado y confirmación final del pedido.

---

## Tecnologías utilizadas

### Frontend (Interfaz Web y Avatar 3D Blender / 2D)
- **React 18 + TypeScript + Vite:** Interfaz reactiva con chat en vivo, micrófono, ticket de pedido editable y catálogo con buscador. Con `?dev` en la URL aparecen las herramientas internas (fuente de datos, estados del avatar y prueba de voz).
- **Three.js (`@react-three/fiber` + `@react-three/drei`):**
  - **Voz natural:** el backend ([speech.py](backend/app/speech.py)) genera la voz con Gemini Live (empieza en ~0.6 s; Gemini TTS queda de respaldo) y la app la reproduce mientras llega; la boca sigue el volumen real. Se cambia con `GEMINI_TTS_VOICE` en `.env`. Sin clave, o si ambas fallan, se usa la voz del navegador.
  - **Modo `3D Blender` (por defecto en computadoras):** Carga [capybara.glb](frontend/public/models/capybara.glb), generado con **Blender 5.3**, con 5 clips (`Greeting`, `Idle`, `Listening`, `Talking`, `Happy`) y *Shape Keys* de boca (`mouthOpen`, `mouthO`, `mouthWide`, `mouthSmile`). La mirada, el parpadeo, las cejas y el giro de cabeza se calculan en vivo en [CapybaraGlb.tsx](frontend/src/components/CapybaraGlb.tsx). El pelaje por capas y la trama de la tela se generan por shader en [capiMaterials.ts](frontend/src/components/capiMaterials.ts).
  - **Modo `2D`:** Marioneta vectorial SVG ([Capybara2D.tsx](frontend/src/components/Capybara2D.tsx)) con el mismo traje: brazos articulados, boca paramétrica, mirada, parpadeo y capas de profundidad. No usa WebGL ni imágenes, así que sirve como versión ligera y es la que se abre primero en celulares. El motor 3D solo se descarga si se elige el 3D.
- **Web Speech API (`SpeechSynthesis` / `SpeechRecognition`) + Web Audio API (`AnalyserNode`):** Voz y escucha en español en el navegador, con canal listo para audio neuronal en streaming.

### Pipeline de Modelado 3D (Blender + Python)
- **Blender 5.3 (`bpy`) + [build_capybara_glb.py](scripts/build_capybara_glb.py):** Script reproducible que esculpe cuerpo, cara y ropa con campos de distancia (numpy + OpenVDB) a partir de las medidas de la ilustración, pinta color y oclusión en los vértices, y crea los *Shape Keys*, el esqueleto y las animaciones. Guarda el editable [capybara.blend](assets/capybara.blend) y el exportado web [capybara.glb](frontend/public/models/capybara.glb). Con `-- --preview CARPETA` también renderiza vistas previas.

### Backend (API, Catálogo Dual, Carrito y Adaptador IA)
- **Python 3.12 + FastAPI + Uvicorn:** API REST rápida y tipada con **Pydantic v2** y **Pydantic Settings**.
- **Conector Dual de Catálogo (`CatalogProvider`):**
  - **Excel (`.xlsx`):** Lectura directa mediante **OpenPyXL** (genera un catálogo de ejemplo automático si no existe).
  - **Base de Datos SQL:** Conector con **SQLAlchemy 2** (SQLite local por defecto, compatible con PostgreSQL o MySQL cambiando `DATABASE_URL`) y endpoint de sincronización Excel → BD.
- **Adaptador IA Desacoplado (`AIProvider`):**
  - `MockSalesAIProvider`: Simulador local de ventas en español conectado al catálogo y carrito reales.
  - `GeminiAIProvider`: Integración lista con el SDK oficial **`google-genai`** y *Function Calling*.
  - `OpenAIAIProvider`: Integración lista con el SDK oficial **`openai`** y *Tool Calling*.
- **Testing & Asset Pipeline:** **Pytest** (pruebas de flujo de catálogo dual, carrito y compra) y **Pillow** (extracción de capas transparentes para el rig 2.5D).

---

## Estructura del proyecto

```text
Avatar-IA/
├── ROADMAP.md                     # Plan estructurado de fases del proyecto
├── .env.example                   # Plantilla de variables de entorno
├── assets/                        # Imágenes conceptuales y editable capybara.blend
├── scripts/
│   └── build_capybara_glb.py      # Generador 3D en Blender (malla, Shape Keys, rig, GLB)
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                # Endpoints FastAPI (/api/catalog, /api/cart, /api/chat)
│   │   ├── config.py              # Configuración (.env)
│   │   ├── models.py              # Esquemas Pydantic (Product, CartSummary, ChatResponse)
│   │   ├── catalog/               # Conectores intercambiables Excel y Base de Datos SQL
│   │   ├── cart/                  # Motor de carrito y cálculos exactos por sesión
│   │   └── ai/                    # Adaptadores Mock, Gemini y OpenAI + herramientas
│   └── tests/                     # Pruebas automatizadas con pytest
└── frontend/
    ├── public/
    │   ├── assets/                # Texturas y capas faciales del avatar 2.5D anterior
    │   └── models/capybara.glb    # Modelo 3D riggeado exportado desde Blender
    └── src/
        ├── App.tsx                # Pantalla principal: avatar, chat y pedido
        ├── hooks/useSpeechAvatar.ts
        └── components/
            ├── Stage3D.tsx        # Escenario Three.js del modo 3D
            ├── CapybaraGlb.tsx    # Cargador GLB con animaciones y Shape Keys de voz
            ├── Capybara2D.tsx     # Marioneta vectorial SVG con gestos y lip-sync
            ├── CatalogModal.tsx   # Catálogo con buscador
            ├── DevPanel.tsx       # Herramientas internas (?dev)
            ├── capiMaterials.ts   # Shaders de pelaje y tela del 3D
            ├── Capybara25D.tsx    # Rig 2.5D anterior (ya no se usa)
            └── Capybara3D.tsx     # Modelo 3D geométrico procedural alternativo
```

---

## Cómo ejecutarlo en local

### 1. Configurar variables de entorno (opcional al inicio)
Copia `.env.example` a `.env` si deseas personalizar el origen del catálogo (`excel` o `database`) o activar tu API key real de **Gemini** (`AI_PROVIDER=gemini`, `GEMINI_API_KEY=...`) u **OpenAI** (`AI_PROVIDER=openai`, `OPENAI_API_KEY=...`).

### 2. Iniciar Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Iniciar Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```

Abre `http://localhost:5173` en tu navegador.

### 4. Ejecutar pruebas
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 5. Regenerar el modelo 3D desde Blender (opcional)
```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --python scripts\build_capybara_glb.py
```
