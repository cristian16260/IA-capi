import type { AvatarAnimationState, HealthResponse } from "../types";

interface DevPanelProps {
  health: HealthResponse | null;
  onState: (state: AvatarAnimationState) => void;
  onTestVoice: () => void;
  onSwitchSource: (source: "excel" | "database") => void;
}

/** Internal tools, only shown when the page is opened with ?dev */
export function DevPanel({ health, onState, onTestVoice, onSwitchSource }: DevPanelProps) {
  return (
    <aside className="dev-panel" aria-label="Herramientas de prueba">
      <span>
        IA: <strong>{health?.ai_provider ?? "…"}</strong> · {health?.product_count ?? 0} productos
      </span>
      <div className="segmented">
        {(["excel", "database"] as const).map((source) => (
          <button
            key={source}
            type="button"
            className={health?.catalog_source === source ? "active" : ""}
            onClick={() => onSwitchSource(source)}
          >
            {source === "excel" ? "Excel" : "Base de datos"}
          </button>
        ))}
      </div>
      <div className="segmented">
        <button type="button" onClick={() => onState("idle")}>
          Reposo
        </button>
        <button type="button" onClick={() => onState("listening")}>
          Escuchar
        </button>
        <button type="button" onClick={onTestVoice}>
          Probar voz
        </button>
        <button type="button" onClick={() => onState("happy")}>
          Celebrar
        </button>
      </div>
    </aside>
  );
}
