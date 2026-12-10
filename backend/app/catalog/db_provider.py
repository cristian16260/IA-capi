"""SQL Database catalog connector via SQLAlchemy (SQLite / PostgreSQL / MySQL)."""

from pathlib import Path
from sqlalchemy import Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.catalog.base import CatalogProvider, SAMPLE_PRODUCTS, normalize_text
from app.models import Product


class Base(DeclarativeBase):
    pass


class ProductRow(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(100), default="General")
    description: Mapped[str] = mapped_column(String(1000), default="")
    price: Mapped[float] = mapped_column(Float, default=0.0)
    stock: Mapped[int] = mapped_column(Integer, default=0)
    unit: Mapped[str] = mapped_column(String(32), default="unidad")

    def to_domain(self) -> Product:
        return Product(
            id=self.id,
            sku=self.sku,
            name=self.name,
            category=self.category,
            description=self.description,
            price=round(float(self.price), 2),
            stock=int(self.stock),
            unit=self.unit,
        )


class DatabaseCatalogProvider(CatalogProvider):
    """Reads product catalog from any SQLAlchemy-compatible database."""

    source_name = "database"

    def __init__(self, database_url: str, seed_if_empty: bool = True) -> None:
        if database_url.startswith("sqlite:///"):
            db_path = Path(database_url.replace("sqlite:///", "", 1))
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(database_url, future=True)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        if seed_if_empty:
            self._seed_default_if_empty()

    def _seed_default_if_empty(self) -> None:
        with self.SessionLocal() as db:
            exists = db.scalar(select(ProductRow.id).limit(1))
            if exists is None:
                self.upsert_products(SAMPLE_PRODUCTS)

    def upsert_products(self, products: list[Product]) -> int:
        with self.SessionLocal() as db:
            for prod in products:
                existing = db.get(ProductRow, prod.id)
                if existing:
                    existing.sku = prod.sku
                    existing.name = prod.name
                    existing.category = prod.category
                    existing.description = prod.description
                    existing.price = prod.price
                    existing.stock = prod.stock
                    existing.unit = prod.unit
                else:
                    db.add(
                        ProductRow(
                            id=prod.id,
                            sku=prod.sku,
                            name=prod.name,
                            category=prod.category,
                            description=prod.description,
                            price=prod.price,
                            stock=prod.stock,
                            unit=prod.unit,
                        )
                    )
            db.commit()
        return len(products)

    def list_products(self) -> list[Product]:
        with self.SessionLocal() as db:
            rows = db.scalars(select(ProductRow).order_by(ProductRow.id)).all()
            return [row.to_domain() for row in rows]

    def get_product(self, product_id: str) -> Product | None:
        target = normalize_text(product_id)
        with self.SessionLocal() as db:
            rows = db.scalars(select(ProductRow)).all()
            for row in rows:
                if normalize_text(row.id) == target or normalize_text(row.sku) == target:
                    return row.to_domain()
        return None

    def search_products(self, query: str, limit: int = 8) -> list[Product]:
        all_products = self.list_products()
        q = normalize_text(query)
        if not q:
            return all_products[:limit]

        tokens = [t for t in q.split() if len(t) > 1]
        scored: list[tuple[int, Product]] = []
        for prod in all_products:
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
