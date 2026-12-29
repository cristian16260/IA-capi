"""Base interface and sample seed data for catalog providers."""

from abc import ABC, abstractmethod
import re
import unicodedata

from app.models import Product


def normalize_text(value: str) -> str:
    """Lowercase and strip accents for resilient Spanish product search."""
    decomposed = unicodedata.normalize("NFD", value.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").strip()


_STOP_WORDS = {
    "algo", "algun", "alguna", "con", "de", "del", "el", "en", "la", "las", "lo", "los",
    "me", "para", "por", "que", "se", "su", "tu", "un", "una", "unos", "unas", "y", "o",
}


def _word_forms(word: str) -> set[str]:
    """The word plus its possible singulars, so 'llaveros' finds 'Llavero'."""
    forms = {word}
    if word.endswith("s"):
        forms.add(word[:-1])
    if word.endswith("es"):
        forms.add(word[:-2])
    if word.endswith("ces"):
        forms.add(word[:-3] + "z")
    return {form for form in forms if form == word or len(form) >= 3}


def rank_products(products: list[Product], query: str, limit: int) -> list[Product]:
    """Products matching the query, best first. Shared by every catalog source."""
    q = normalize_text(query)
    if not q:
        return products[:limit]

    tokens = [t for t in re.findall(r"[a-z0-9-]+", q) if len(t) > 1 and t not in _STOP_WORDS]
    # A word every product name has ("capibara" here) tells nothing apart, so it only
    # counts when the customer typed nothing more specific
    names = [re.findall(r"[a-z0-9-]+", normalize_text(p.name)) for p in products]
    specific = [
        t for t in tokens
        if not all(any(w.startswith(tuple(_word_forms(t))) for w in words) for words in names)
    ]
    tokens = specific or tokens
    scored: list[tuple[int, Product]] = []
    for prod in products:
        name = normalize_text(prod.name)
        name_words = re.findall(r"[a-z0-9-]+", name)
        other_words = re.findall(
            r"[a-z0-9-]+",
            normalize_text(f"{prod.id} {prod.sku} {prod.category} {prod.description}"),
        )
        score = 5 if q in name else 0
        if q in (normalize_text(prod.id), normalize_text(prod.sku)):
            score += 10
        for token in tokens:
            forms = tuple(_word_forms(token))
            if any(word.startswith(forms) for word in name_words):
                score += 3
            elif any(word.startswith(forms) for word in other_words):
                score += 1
        if score > 0:
            scored.append((score, prod))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [prod for _, prod in scored[:limit]]


SAMPLE_PRODUCTS: list[Product] = [
    Product(
        id="P001",
        sku="CAP-001",
        name="Taza Capibara Relax",
        category="Hogar",
        description="Taza de cerámica 350ml con diseño de capibara tomando mate.",
        price=35.0,
        stock=25,
        unit="unidad",
    ),
    Product(
        id="P002",
        sku="CAP-002",
        name="Peluche Capibara Mochilero",
        category="Peluches",
        description="Peluche suave de 30cm con mochila de tortuga desmontable.",
        price=65.0,
        stock=15,
        unit="unidad",
    ),
    Product(
        id="P003",
        sku="CAP-003",
        name="Llavero Capibara Naranja",
        category="Accesorios",
        description="Llavero de silicona 3D con una mandarina en la cabeza.",
        price=18.0,
        stock=40,
        unit="unidad",
    ),
    Product(
        id="P004",
        sku="CAP-004",
        name="Termo Térmico Capibara",
        category="Hogar",
        description="Termo de acero inoxidable 500ml mantiene frío/calor por 12 horas.",
        price=79.0,
        stock=12,
        unit="unidad",
    ),
    Product(
        id="P005",
        sku="CAP-005",
        name="Cuaderno Capibara Office",
        category="Papelería",
        description="Cuaderno tapa dura A5 de 100 hojas rayadas ecológicas.",
        price=28.0,
        stock=30,
        unit="unidad",
    ),
    Product(
        id="P006",
        sku="CAP-006",
        name="Polera Capibara Chill",
        category="Ropa",
        description="Polera de algodón 100% unisex talla estándar color arena.",
        price=95.0,
        stock=10,
        unit="unidad",
    ),
    Product(
        id="P007",
        sku="CAP-007",
        name="Pack Stickers Capibara x20",
        category="Papelería",
        description="Set de 20 stickers impermeables para laptop y termos.",
        price=15.0,
        stock=50,
        unit="pack",
    ),
    Product(
        id="P008",
        sku="CAP-008",
        name="Lámpara LED Capibara Suave",
        category="Hogar",
        description="Lámpara recargable de silicona con luz cálida regulable.",
        price=89.0,
        stock=8,
        unit="unidad",
    ),
]


class CatalogProvider(ABC):
    """Contract implemented by both Excel and SQL database catalog sources."""

    source_name: str = "base"

    @abstractmethod
    def list_products(self) -> list[Product]:
        """Return all available products in the catalog."""

    @abstractmethod
    def get_product(self, product_id: str) -> Product | None:
        """Fetch a single product by exact ID or SKU."""

    @abstractmethod
    def search_products(self, query: str, limit: int = 8) -> list[Product]:
        """Search products matching name, SKU, category, or description."""

    def reload(self) -> int:
        """Optional hook to refresh cached catalog data; returns product count."""
        return len(self.list_products())
