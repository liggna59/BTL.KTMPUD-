"""F4 Product, unit conversion, weighted-average cost, and 7-column Excel import service."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import openpyxl
from pydantic import BaseModel, ConfigDict, Field

from src.core.errors import AppError, ErrorCode
from src.core.models import (
    CategoryDTO,
    ProductDTO,
    ProductUnitDTO,
    StockMovementDTO,
    StrictDecimal,
)
from src.core.pricing import (
    calc_weighted_average_cost,
    convert_to_base_qty,
    ensure_decimal,
    round_money_2dp,
    round_qty,
)
from src.core.text_normalizer import normalize_vi_search
from src.infra.logger import redact_sensitive, setup_logger
from src.repositories.interfaces import IUnitOfWork


class StockImportResultDTO(BaseModel):
    """Result DTO after a weighted-average stock import transaction."""

    model_config = ConfigDict(frozen=True)

    product: ProductDTO
    added_base_qty: StrictDecimal
    base_unit_cost: StrictDecimal
    new_average_cost: StrictDecimal
    movement_id: int


class ExcelImportRowDTO(BaseModel):
    """Validated row parsed from a 7-column Excel stock import file."""

    model_config = ConfigDict(frozen=True)

    row_number: int = Field(ge=2)
    sku: str = Field(min_length=1, max_length=50)
    product_name: str = Field(min_length=1, max_length=200)
    category_name: str = Field(min_length=1, max_length=100)
    unit_name: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(gt=Decimal("0"))
    import_qty: StrictDecimal = Field(gt=Decimal("0"))
    import_unit_cost: StrictDecimal = Field(ge=Decimal("0"))


class ExcelImportErrorDTO(BaseModel):
    """Row-level validation error produced during Excel import preview."""

    model_config = ConfigDict(frozen=True)

    row_number: int = Field(ge=1)
    message: str


class ExcelImportPreviewDTO(BaseModel):
    """Preview result before committing a 7-column Excel import."""

    model_config = ConfigDict(frozen=True)

    valid_rows: tuple[ExcelImportRowDTO, ...] = ()
    errors: tuple[ExcelImportErrorDTO, ...] = ()


class ExcelImportSummaryDTO(BaseModel):
    """Commit summary after applying Excel 7-column stock import."""

    model_config = ConfigDict(frozen=True)

    total_rows_imported: int = Field(ge=0)
    created_products: int = Field(ge=0)
    updated_products: int = Field(ge=0)


def _cell_to_decimal_str(raw: object, field_label: str) -> Decimal:
    """Safely convert an openpyxl cell value into Decimal via string boundary."""
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"Thiếu giá trị số cho {field_label}.")
    text = str(raw).strip().replace(",", "")
    if not text:
        raise ValueError(f"Ô {field_label} đang trống.")
    return ensure_decimal(text)


class ProductService:
    """Service layer for F4 inventory, unit conversion, and weighted-average costing."""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory
        self._logger = setup_logger()

    def search_products(
        self,
        query: str,
        limit: int = 15,
        active_only: bool = True,
    ) -> list[ProductDTO]:
        """Search products using accent-free token matching."""
        with self._uow_factory() as uow:
            return uow.products.search(query=query, limit=limit, active_only=active_only)

    def list_products(
        self,
        query: str = "",
        limit: int = 500,
        active_only: bool = False,
    ) -> list[ProductDTO]:
        """List or filter products across inventory statuses."""
        with self._uow_factory() as uow:
            return uow.products.search(query=query, limit=limit, active_only=active_only)

    def get_product(self, product_id: int) -> ProductDTO | None:
        """Fetch product with alternative units."""
        with self._uow_factory() as uow:
            return uow.products.get_by_id(product_id)

    def get_by_sku(self, sku: str) -> ProductDTO | None:
        """Fetch product by SKU."""
        with self._uow_factory() as uow:
            return uow.products.get_by_sku(sku.strip())

    def list_low_stock(self) -> list[ProductDTO]:
        """Return ACTIVE products with ``stock_qty <= min_stock_alert``."""
        with self._uow_factory() as uow:
            return uow.products.list_low_stock()

    def list_categories(self) -> list[CategoryDTO]:
        """List all categories."""
        with self._uow_factory() as uow:
            return uow.categories.list_all()

    def create_category(self, name: str, description: str | None = None) -> CategoryDTO:
        """Create a new product category (or return existing matching name)."""
        clean = name.strip()
        if not clean:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Tên nhóm hàng không được để trống.",
            )
        with self._uow_factory() as uow:
            for existing in uow.categories.list_all():
                if existing.name.strip().lower() == clean.lower():
                    return existing
            return uow.categories.create(
                CategoryDTO(name=clean[:100], description=(description or "").strip() or None)
            )

    def upsert_product(self, product: ProductDTO) -> ProductDTO:
        """Insert or update a product while synchronizing accent-free ``search_text``."""
        normalized_search = normalize_vi_search(f"{product.sku} {product.name}")[:255]
        normalized_dto = product.model_copy(update={"search_text": normalized_search})
        with self._uow_factory() as uow:
            saved = uow.products.upsert(normalized_dto)
            self._logger.info(
                "Upsert product %s",
                redact_sensitive({"sku": saved.sku, "status": saved.status}),
            )
            return saved

    def upsert_product_unit(self, product_id: int, unit: ProductUnitDTO) -> ProductUnitDTO:
        """Add or update an alternative unit conversion (e.g. 1 Cuon = 100 met)."""
        with self._uow_factory() as uow:
            product = uow.products.get_by_id(product_id)
            if product is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy sản phẩm ID={product_id}.",
                )
            return uow.products.upsert_unit(product_id, unit)

    def import_stock(
        self,
        product_id: int,
        quantity: Decimal,
        import_unit_cost: Decimal,
        *,
        unit_name: str | None = None,
        conversion_rate: Decimal | None = None,
        ref_code: str | None = None,
        note: str = "",
    ) -> StockImportResultDTO:
        """Import stock lot and recompute moving weighted-average cost in one ACID tx."""
        qty_dec = ensure_decimal(quantity)
        cost_dec = ensure_decimal(import_unit_cost)
        if qty_dec <= Decimal("0") or cost_dec < Decimal("0"):
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số lượng nhập phải > 0 và đơn giá nhập không được âm.",
            )

        with self._uow_factory() as uow:
            product = uow.products.get_by_id(product_id)
            if product is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy sản phẩm ID={product_id}.",
                )

            rate_dec = self._resolve_conversion_rate(
                product=product,
                unit_name=unit_name,
                explicit_rate=conversion_rate,
            )
            base_qty = convert_to_base_qty(qty_dec, rate_dec)
            base_unit_cost = round_money_2dp(cost_dec / rate_dec)
            new_avg_cost = calc_weighted_average_cost(
                current_stock_qty=product.stock_qty,
                current_cost=product.current_cost,
                import_base_qty=base_qty,
                import_base_unit_cost=base_unit_cost,
            )
            new_stock = round_qty(product.stock_qty + base_qty)
            if product.status == "OUT_OF_STOCK" and new_stock > Decimal("0"):
                uow.products.upsert(
                    product.model_copy(
                        update={
                            "stock_qty": new_stock,
                            "current_cost": new_avg_cost,
                            "status": "ACTIVE",
                        }
                    )
                )
            else:
                uow.products.adjust_stock_and_cost(
                    product_id=product_id,
                    new_stock_qty=new_stock,
                    new_current_cost=new_avg_cost,
                )

            movement = uow.stock_movements.add(
                StockMovementDTO(
                    product_id=product_id,
                    movement_type="IMPORT",
                    qty_delta=base_qty,
                    unit_cost=base_unit_cost,
                    ref_code=ref_code,
                    note=note or f"Nhập kho {qty_dec} {unit_name or product.base_unit}",
                )
            )
            updated_product = uow.products.get_by_id(product_id)
            assert updated_product is not None
            assert movement.movement_id is not None

        self._logger.info(
            "Imported stock %s",
            redact_sensitive({"sku": updated_product.sku, "ref_code": ref_code}),
        )
        return StockImportResultDTO(
            product=updated_product,
            added_base_qty=base_qty,
            base_unit_cost=base_unit_cost,
            new_average_cost=new_avg_cost,
            movement_id=movement.movement_id,
        )

    def adjust_stock(self, product_id: int, qty_delta: Decimal, *, note: str = "") -> ProductDTO:
        """Manually adjust stock quantity in base unit and record ADJUST movement."""
        delta_dec = ensure_decimal(qty_delta)
        if delta_dec == Decimal("0"):
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số lượng điều chỉnh kiểm kê phải khác 0.",
            )
        with self._uow_factory() as uow:
            product = uow.products.get_by_id(product_id)
            if product is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy sản phẩm ID={product_id}.",
                )
            new_stock = round_qty(product.stock_qty + delta_dec)
            uow.products.adjust_stock_and_cost(product_id=product_id, new_stock_qty=new_stock)
            uow.stock_movements.add(
                StockMovementDTO(
                    product_id=product_id,
                    movement_type="ADJUST",
                    qty_delta=delta_dec,
                    unit_cost=product.current_cost,
                    ref_code="STOCK-ADJUST",
                    note=note or "Kiểm kê điều chỉnh tồn kho",
                )
            )
            refetched = uow.products.get_by_id(product_id)
            assert refetched is not None
            return refetched

    def preview_excel_import_7col(self, xlsx_path: Path) -> ExcelImportPreviewDTO:
        """Parse and validate 7-column stock import Excel file without touching the DB.

        Columns: ``sku | product_name | category_name | unit_name |
        conversion_rate | import_qty | import_unit_cost``.
        """
        if not xlsx_path.exists():
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                f"Không tìm thấy tệp Excel nhập kho: {xlsx_path}",
            )

        wb = openpyxl.load_workbook(str(xlsx_path), data_only=True)
        try:
            ws = wb.active
            valid_rows: list[ExcelImportRowDTO] = []
            errors: list[ExcelImportErrorDTO] = []

            for row_idx, raw_row in enumerate(
                ws.iter_rows(min_row=2, max_col=7, values_only=True),
                start=2,
            ):
                if all(v is None or str(v).strip() == "" for v in raw_row):
                    continue
                try:
                    sku = str(raw_row[0] or "").strip()
                    name = str(raw_row[1] or "").strip()
                    cat_name = str(raw_row[2] or "").strip()
                    unit_name = str(raw_row[3] or "").strip()
                    if not sku or not name or not cat_name or not unit_name:
                        raise ValueError("Thiếu thông tin SKU, tên hàng, nhóm hàng hoặc ĐVT.")
                    rate = _cell_to_decimal_str(raw_row[4], "Tỷ lệ quy đổi")
                    qty = _cell_to_decimal_str(raw_row[5], "Số lượng nhập")
                    unit_cost = _cell_to_decimal_str(raw_row[6], "Đơn giá nhập")
                    valid_rows.append(
                        ExcelImportRowDTO(
                            row_number=row_idx,
                            sku=sku,
                            product_name=name,
                            category_name=cat_name,
                            unit_name=unit_name,
                            conversion_rate=rate,
                            import_qty=qty,
                            import_unit_cost=unit_cost,
                        )
                    )
                except (ValueError, TypeError, AppError) as exc:
                    errors.append(ExcelImportErrorDTO(row_number=row_idx, message=str(exc)))
        finally:
            wb.close()

        return ExcelImportPreviewDTO(valid_rows=tuple(valid_rows), errors=tuple(errors))

    def commit_excel_import_7col(
        self,
        rows: list[ExcelImportRowDTO],
        *,
        ref_code: str = "IMPORT-EXCEL",
    ) -> ExcelImportSummaryDTO:
        """Commit validated 7-column Excel import rows in one ACID transaction."""
        if not rows:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Không có dòng hợp lệ nào để nhập kho từ Excel.",
            )

        created_count = 0
        updated_count = 0

        with self._uow_factory() as uow:
            existing_cats = {
                c.name.strip().lower(): c for c in uow.categories.list_all()
            }

            for row in rows:
                cat_key = row.category_name.strip().lower()
                category = existing_cats.get(cat_key)
                if category is None:
                    category = uow.categories.create(CategoryDTO(name=row.category_name.strip()))
                    existing_cats[cat_key] = category
                assert category.category_id is not None

                base_qty = convert_to_base_qty(row.import_qty, row.conversion_rate)
                base_unit_cost = round_money_2dp(row.import_unit_cost / row.conversion_rate)

                product = uow.products.get_by_sku(row.sku.strip())
                if product is None:
                    base_unit = row.unit_name if row.conversion_rate == Decimal("1") else "cái"
                    product = uow.products.upsert(
                        ProductDTO(
                            sku=row.sku.strip(),
                            category_id=category.category_id,
                            name=row.product_name.strip(),
                            base_unit=base_unit,
                            current_cost=base_unit_cost,
                            selling_price=base_unit_cost,
                            stock_qty=Decimal("0"),
                            status="ACTIVE",
                        )
                    )
                    created_count += 1
                else:
                    updated_count += 1

                assert product.product_id is not None
                if (
                    row.conversion_rate > Decimal("1")
                    and row.unit_name.strip().lower() != product.base_unit.strip().lower()
                ):
                    target_unit = row.unit_name.strip().lower()
                    existing_alt = next(
                        (u for u in product.units if u.unit_name.strip().lower() == target_unit),
                        None,
                    )
                    if existing_alt is None:
                        uow.products.upsert_unit(
                            product.product_id,
                            ProductUnitDTO(
                                unit_name=row.unit_name.strip(),
                                conversion_rate=row.conversion_rate,
                                unit_price=row.import_unit_cost,
                            ),
                        )
                    elif existing_alt.conversion_rate != row.conversion_rate:
                        uow.products.upsert_unit(
                            product.product_id,
                            existing_alt.model_copy(
                                update={"conversion_rate": row.conversion_rate}
                            ),
                        )

                new_avg_cost = calc_weighted_average_cost(
                    current_stock_qty=product.stock_qty,
                    current_cost=product.current_cost,
                    import_base_qty=base_qty,
                    import_base_unit_cost=base_unit_cost,
                )
                new_stock = round_qty(product.stock_qty + base_qty)
                if product.status == "OUT_OF_STOCK" and new_stock > Decimal("0"):
                    uow.products.upsert(
                        product.model_copy(
                            update={
                                "stock_qty": new_stock,
                                "current_cost": new_avg_cost,
                                "status": "ACTIVE",
                            }
                        )
                    )
                else:
                    uow.products.adjust_stock_and_cost(
                        product_id=product.product_id,
                        new_stock_qty=new_stock,
                        new_current_cost=new_avg_cost,
                    )
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=product.product_id,
                        movement_type="IMPORT",
                        qty_delta=base_qty,
                        unit_cost=base_unit_cost,
                        ref_code=ref_code,
                        note=(
                            f"Excel import dòng {row.row_number}: "
                            f"{row.import_qty} {row.unit_name}"
                        ),
                    )
                )

        return ExcelImportSummaryDTO(
            total_rows_imported=len(rows),
            created_products=created_count,
            updated_products=updated_count,
        )

    @staticmethod
    def _resolve_conversion_rate(
        *,
        product: ProductDTO,
        unit_name: str | None,
        explicit_rate: Decimal | None,
    ) -> Decimal:
        if explicit_rate is not None:
            rate = ensure_decimal(explicit_rate)
            if rate <= Decimal("0"):
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    "Tỷ lệ quy đổi phải lớn hơn 0.",
                )
            return rate
        if unit_name is None or unit_name.strip().lower() == product.base_unit.strip().lower():
            return Decimal("1")
        target = unit_name.strip().lower()
        for alt in product.units:
            if alt.unit_name.strip().lower() == target:
                return alt.conversion_rate
        raise AppError(
            ErrorCode.ERR_INVALID_INPUT,
            f"Không tìm thấy đơn vị tính '{unit_name}' cho sản phẩm {product.sku}.",
        )
