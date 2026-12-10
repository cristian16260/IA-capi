"""Factory and sync utilities for switching between Excel and Database catalogs."""

from app.catalog.base import CatalogProvider
from app.catalog.db_provider import DatabaseCatalogProvider
from app.catalog.excel_provider import ExcelCatalogProvider
from app.config import Settings


def get_catalog_provider(settings: Settings, source_override: str | None = None) -> CatalogProvider:
    source = (source_override or settings.catalog_source).lower()
    if source == "database":
        return DatabaseCatalogProvider(settings.database_url)
    return ExcelCatalogProvider(settings.excel_catalog_path)


def sync_excel_to_database(settings: Settings) -> int:
    """Import products from the configured Excel file into the SQL database."""
    excel = ExcelCatalogProvider(settings.excel_catalog_path)
    db = DatabaseCatalogProvider(settings.database_url, seed_if_empty=False)
    products = excel.list_products()
    return db.upsert_products(products)
