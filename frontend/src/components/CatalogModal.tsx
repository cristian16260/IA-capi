import { useEffect, useMemo, useRef, useState } from "react";
import type { Product } from "../types";
import { Icon } from "./Icons";

interface CatalogModalProps {
  products: Product[];
  quantities: Record<string, number>;
  currency: string;
  onAdd: (product: Product) => void;
  onClose: () => void;
}

const LOW_STOCK = 10;
const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export function CatalogModal({ products, quantities, currency, onAdd, onClose }: CatalogModalProps) {
  const [query, setQuery] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    searchRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      opener?.focus();
    };
  }, [onClose]);

  const shown = useMemo(() => {
    const q = plain(query.trim());
    return products.filter((p) => plain(`${p.name} ${p.category} ${p.description}`).includes(q));
  }, [products, query]);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-box"
        role="dialog"
        aria-modal="true"
        aria-labelledby="catalog-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <h2 id="catalog-title">Catálogo</h2>
          <input
            ref={searchRef}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar producto"
            aria-label="Buscar producto"
          />
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Cerrar catálogo">
            <Icon name="close" />
          </button>
        </div>

        <div className="catalog-grid">
          {shown.map((p) => {
            const inCart = quantities[p.id] ?? 0;
            const soldOut = inCart >= p.stock;
            return (
              <article key={p.id} className="product-card">
                <span className="product-category">{p.category}</span>
                <h3>{p.name}</h3>
                <p>{p.description}</p>
                <div className="product-foot">
                  <div>
                    <strong>
                      {currency} {p.price.toFixed(2)}
                    </strong>
                    {p.stock <= LOW_STOCK && <small>Quedan {p.stock}</small>}
                  </div>
                  <button type="button" className="btn-primary" disabled={soldOut} onClick={() => onAdd(p)}>
                    {soldOut ? "Sin stock" : inCart > 0 ? `Agregar (${inCart})` : "Agregar"}
                  </button>
                </div>
              </article>
            );
          })}
          {shown.length === 0 && <p className="empty">No hay productos que coincidan con “{query}”.</p>}
        </div>
      </div>
    </div>
  );
}
