export type AvatarAnimationState = "idle" | "listening" | "talking" | "happy";

export interface Product {
  id: string;
  sku: string;
  name: string;
  category: string;
  description: string;
  price: number;
  stock: number;
  unit: string;
}

export interface CartItem {
  product_id: string;
  sku: string;
  name: string;
  unit_price: number;
  quantity: number;
  subtotal: number;
}

export interface CartSummary {
  session_id: string;
  items: CartItem[];
  total_items: number;
  total_amount: number;
  currency_symbol: string;
  status: "open" | "confirmed";
  order_code: string | null;
  speech_id?: string | null;
}

export interface ToolActionLog {
  tool: string;
  arguments: Record<string, unknown>;
  result_summary: string;
}

export interface ChatResponse {
  session_id: string;
  reply_text: string;
  avatar_state: AvatarAnimationState;
  cart: CartSummary;
  referenced_products: Product[];
  tool_actions: ToolActionLog[];
  provider_used: string;
  speech_id?: string | null;
}

export interface HealthResponse {
  status: string;
  catalog_source: "excel" | "database";
  product_count: number;
  ai_provider: string;
  ai_ready_keys: {
    gemini: boolean;
    openai: boolean;
  };
}

export interface ChatMessage {
  id: string;
  sender: "user" | "capi";
  text: string;
  referencedProducts?: Product[];
}
