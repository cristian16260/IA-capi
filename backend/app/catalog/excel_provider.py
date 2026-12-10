"""Excel (.xlsx) catalog connector."""

from pathlib import Path
from openpyxl import Workbook, load_workbook

from app.catalog.base import CatalogProvider, SAMPLE_PRODUCTS, normalize_text
from app.models import Product


class ExcelCatalogProvider(CatalogProvider):
    """Reads product catalog directly from an Excel workbook (.xlsx)."""

    source_name = "excel"

    def __init__(self, file_path: str | Path) -> None:
        self.file_path = Path(file_path)
        self._products: list[Product] = []
        self._ensure_workbook_exists()
        self.reload()

    def _ensure_workbook_exists(self) -> None:
        if self.file_path.exists():
            return
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()
        ws = wb.active
        ws.title = "Productos"
        ws.append(["id", "sku", "name", "category", "description", "price", "stock", "unit"])
        for prod in SAMPLE_PRODUCTS:
            ws.append(
                [
                    prod.id,
                    prod.sku,
                    prod.name,
                    prod.category,
                    prod.description,
                    prod.price,
                    prod.stock,
                    prod.unit,
                ]
            )
        wb.save(self.file_path)

    def reload(self) -> int:
        wb = load_workbook(self.file_path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        if not rows:
            self._products = []
            return 0

        headers = [normalize_text(str(h or "")) for h in rows[0]]
        header_map = self._map_headers(headers)

        loaded: list[Product] = []
        for idx, row in enumerate(rows[1:], start=1):
            if not row or all(cell is None for cell in row):
                continue
            name = str(self._get_cell(row, header_map.get("name"), "")).strip()
            if not name:
                continue
            prod_id = str(self._get_cell(row, header_map.get("id"), f"P{idx:03d}")).strip()
            sku = str(self._get_cell(row, header_map.get("sku"), prod_id)).strip()
            category = str(self._get_cell(row, header_map.get("category"), "General")).strip()
            description = str(self._get_cell(row, header_map.get("description"), "")).strip()
            price_raw = self._get_cell(row, header_map.get("price"), 0)
            stock_raw = self._get_cell(row, header_map.get("stock"), 0)
            unit = str(self._get_cell(row, header_map.get("unit"), "unidad")).strip() or "unidad"

            loaded.append(
                Product(
                    id=prod_id,
                    sku=sku,
                    name=name,
                    category=category,
                    description=description,
                    price=round(float(price_raw or 0), 2),
                    stock=max(0, int(float(stock_raw or 0))),
                    unit=unit,
                )
            )
        self._products = loaded
        return len(self._products)

    @staticmethod
    def _map_headers(headers: list[str]) -> dict[str, int]:
        aliases = {
            "id": {"id", "codigo", "producto_id"},
            "sku": {"sku", "referencia", "cod"},
            "name": {"name", "nombre", "producto", "titulo"},
            "category": {"category", "categoria", "rubro"},
            "description": {"description", "descripcion", "detalle"},
            "price": {"price", "precio", "precio_unitario", "valor"},
            "stock": {"stock", "cantidad", "inventario", "disponible"},
            "unit": {"unit", "unidad", "medida"},
        }
        mapping: dict[str, int] = {}
        for field, names in aliases.items():
            for i, col in enumerate(headers):
                if col in names:
                    mapping[field] = i
                    break
        return mapping

    @staticmethod
    def _get_cell(row: tuple, idx: int | None, default):
        if idx is None or idx >= len(row) or row[idx] is None:
            return default
        return row[idx]

    def list_products(self) -> list[Product]:
        return list(self._products)

    def get_product(self, product_id: str) -> Product | None:
        target = normalize_text(product_id)
        for prod in self._products:
            if normalize_text(prod.id) == target or normalize_text(prod.sku) == target:
                return prod
        return None

    def search_products(self, query: str, limit: int = 8) -> list[Product]:
        q = normalize_text(query)
        if not q:
            return self._products[:limit]

        tokens = [t for t in q.split() if len(t) > 1]
        scored: list[tuple[int, Product]] = []
        for prod in self._products:
            haystack = normalize_text(
                f"{prod.id} {prod.sku} {prod.name} {prod.category} {prod.description}"
            )
            score = 0
            if q in normalize_text(prod.name):
                score += 5
            if q == normalize_text(prod.id) or q == normalize_text(prod.sku):
                score += 10
            for tok in tokens:
                if tok in haystack:
                    score += 2
            if score > 0:
                scored.append((score, prod))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [prod for _, prod in scored[:limit]]
