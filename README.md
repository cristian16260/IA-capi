# Capi — Vendedor Virtual IA (Avatar 2.5D / 3D)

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

### Frontend (Interfaz Web y Avatar 3D Blender / 2.5D)
- **React 18 + TypeScript + Vite:** Interfaz reactiva con chat en vivo, micrófono, ticket de pedido editable y selector de fuente de datos.
- **Three.js (`@react-three/fiber` + `@react-three/drei`):**
  - **Modo `3D Blender` (activo por defecto):** Carga el modelo orgánico [capybara.glb](frontend/public/models/capybara.glb) generado con **Blender 5.3** (`useGLTF` + `useAnimations`), con esqueleto completo, 4 clips de animación (`Idle`, `Listening`, `Talking`, `Happy`) y *Shape Keys* reales (`mouthOpen`, `mouthO`, `mouthSmile`, `eyeBlink`) para *lip-sync* y parpadeo.
  - **Modo `2.5D`:** Rig animado estilo Live2D directamente sobre la ilustración del capibara ([capybara-25d.png](frontend/public/assets/capybara-25d.png)) con capas faciales independientes (párpados y mentón móvil) y deformación suave de vértices en tiempo real.
- **Web Speech API (`SpeechSynthesis` / `SpeechRecognition`) + Web Audio API (`AnalyserNode`):** Voz y escucha en español en el navegador, con canal listo para audio neuronal en streaming.

### Pipeline de Modelado 3D (Blender + Python)
- **Blender 5.3 (`bpy`) + [build_capybara_glb.py](scripts/build_capybara_glb.py):** Script reproducible que construye el cuerpo orgánico continuo (*Voxel Remesh* + suavizado), pinta los colores en vértices, ajusta el chaleco/cuello/corbata por *raycast*, crea los *Shape Keys* faciales y las animaciones esqueléticas, guardando tanto el editable [capybara.blend](assets/capybara.blend) como el exportado web [capybara.glb](frontend/public/models/capybara.glb).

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
    │   ├── assets/                # Texturas y capas faciales del avatar 2.5D
    │   └── models/capybara.glb    # Modelo 3D riggeado exportado desde Blender
    └── src/
        ├── App.tsx                # UI de chat, ticket en vivo y controles
        ├── hooks/useSpeechAvatar.ts
        └── components/
            ├── Stage3D.tsx        # Escenario Three.js (selector 3D Blender / 2.5D)
            ├── CapybaraGlb.tsx    # Cargador GLB con animaciones y Shape Keys de voz
            ├── Capybara25D.tsx    # Rig 2.5D con deformación, parpadeo y lip-sync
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
