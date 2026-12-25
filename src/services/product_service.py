"""F4 Product, unit conversion, weighted-average cost, and 7-column Excel import service."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from pydantic import BaseModel, ConfigDict, Field

from src.core.errors import AppError, ErrorCode
from src.core.models import (
    AuditLogDTO,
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


class StockAdjustResultDTO(BaseModel):
    """Result DTO after an inventory count / stock adjustment transaction."""

    model_config = ConfigDict(frozen=True)

    product: ProductDTO
    previous_qty: StrictDecimal
    actual_qty: StrictDecimal
    qty_delta: StrictDecimal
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
            existing_cats = {c.name.strip().lower(): c for c in uow.categories.list_all()}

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
                            f"Excel import dòng {row.row_number}: {row.import_qty} {row.unit_name}"
                        ),
                    )
                )

        return ExcelImportSummaryDTO(
            total_rows_imported=len(rows),
            created_products=created_count,
            updated_products=updated_count,
        )

    def reconcile_stock_count(
        self,
        product_id: int,
        actual_stock_qty: Decimal,
        reason: str,
        *,
        ref_code: str | None = None,
    ) -> StockAdjustResultDTO:
        """Audit / adjust product stock to an observed physical count in one ACID tx."""
        actual_dec = round_qty(ensure_decimal(actual_stock_qty))
        clean_reason = reason.strip()
        if not clean_reason:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Vui lòng nhập lý do kiểm kê / điều chỉnh tồn kho.",
            )
        code = (ref_code or "").strip() or f"KK-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

        with self._uow_factory() as uow:
            product = uow.products.get_by_id(product_id)
            if product is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy vật tư ID={product_id}.",
                )
            prev_qty = product.stock_qty
            delta = round_qty(actual_dec - prev_qty)
            if delta == Decimal("0"):
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    "Số lượng tồn thực tế trùng với tồn trên hệ thống (chênh lệch = 0).",
                )

            new_status = product.status
            if product.status == "OUT_OF_STOCK" and actual_dec > Decimal("0"):
                new_status = "ACTIVE"
            elif product.status == "ACTIVE" and actual_dec <= Decimal("0"):
                new_status = "OUT_OF_STOCK"

            if new_status != product.status:
                uow.products.upsert(
                    product.model_copy(update={"stock_qty": actual_dec, "status": new_status})
                )
            else:
                uow.products.adjust_stock_and_cost(
                    product_id=product_id,
                    new_stock_qty=actual_dec,
                    new_current_cost=None,
                )

            movement = uow.stock_movements.add(
                StockMovementDTO(
                    product_id=product_id,
                    movement_type="ADJUST",
                    qty_delta=delta,
                    unit_cost=product.current_cost,
                    ref_code=code,
                    note=f"Kiểm kê: {clean_reason} ({prev_qty} -> {actual_dec})",
                )
            )
            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="STOCK_ADJUST",
                    ref_code=code,
                    detail_json=json.dumps(
                        {
                            "product_id": product_id,
                            "previous_qty": str(prev_qty),
                            "actual_qty": str(actual_dec),
                            "delta": str(delta),
                            "reason": clean_reason,
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            updated = uow.products.get_by_id(product_id)
            assert updated is not None
            assert movement.movement_id is not None

        self._logger.info("Adjusted stock for product_id=%s ref=%s", product_id, code)
        return StockAdjustResultDTO(
            product=updated,
            previous_qty=prev_qty,
            actual_qty=actual_dec,
            qty_delta=delta,
            movement_id=movement.movement_id,
        )

    def list_stock_movements(
        self,
        product_id: int,
        limit: int = 100,
    ) -> list[StockMovementDTO]:
        """Return stock card ledger movements for a product (newest first)."""
        with self._uow_factory() as uow:
            return uow.stock_movements.list_by_product(product_id, limit=limit)

    def export_inventory_excel(
        self,
        output_path: Path,
        *,
        include_cost: bool = True,
    ) -> tuple[Path, str | None]:
        """Export current warehouse inventory & stock valuation to a dynamic Excel report."""
        with self._uow_factory() as uow:
            products = uow.products.search("", limit=5000, active_only=False)
            cats = {c.category_id: c.name for c in uow.categories.list_all()}
            settings = uow.app_settings.get_all()

        store_name = settings.get("store_name", "Cửa hàng Vật tư Điện nước")
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "BaoCao_TonKho"

        ws.merge_cells("A1:I1" if include_cost else "A1:G1")
        ws["A1"] = f"BÁO CÁO TỒN KHO VẬT TƯ — {store_name.upper()}"
        ws["A1"].font = Font(name="Arial", size=14, bold=True, color="00338D")
        ws["A1"].alignment = Alignment(horizontal="center")

        ws.merge_cells("A2:I2" if include_cost else "A2:G2")
        ws["A2"] = f"Ngày lập: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        ws["A2"].alignment = Alignment(horizontal="center")

        headers = ["STT", "Tên vật tư", "Nhóm hàng", "ĐVT", "Tồn kho", "Tồn tối thiểu", "Giá bán"]
        if include_cost:
            headers.extend(["Giá vốn BQ", "Giá trị tồn kho"])

        hdr_fill = PatternFill("solid", fgColor="00338D")
        hdr_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        thin = Side(style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        for ci, label in enumerate(headers, start=1):
            cell = ws.cell(row=4, column=ci, value=label)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        start_row = 5
        for idx, p in enumerate(products, start=1):
            r = start_row + idx - 1
            ws.cell(row=r, column=1, value=idx)
            ws.cell(row=r, column=2, value=p.name)
            ws.cell(row=r, column=3, value=cats.get(p.category_id, ""))
            ws.cell(row=r, column=4, value=p.base_unit)
            ws.cell(row=r, column=5, value=float(p.stock_qty))
            ws.cell(row=r, column=6, value=float(p.min_stock_alert))
            ws.cell(row=r, column=7, value=float(p.selling_price))
            ws.cell(row=r, column=7).number_format = "#,##0"
            if include_cost:
                ws.cell(row=r, column=8, value=float(p.current_cost))
                ws.cell(row=r, column=8).number_format = "#,##0"
                ws.cell(row=r, column=9, value=f"=ROUND(E{r}*H{r},0)")
                ws.cell(row=r, column=9).number_format = "#,##0"
            for ci in range(1, len(headers) + 1):
                ws.cell(row=r, column=ci).border = border

        end_row = start_row + len(products) - 1
        sum_row = end_row + 1
        ws.cell(row=sum_row, column=2, value="TỔNG CỘNG").font = Font(bold=True)
        ws.cell(row=sum_row, column=5, value=f"=SUM(E{start_row}:E{end_row})" if products else 0)
        ws.cell(row=sum_row, column=5).font = Font(bold=True)
        if include_cost:
            val_cell = ws.cell(
                row=sum_row,
                column=9,
                value=f"=SUM(I{start_row}:I{end_row})" if products else 0,
            )
            val_cell.font = Font(bold=True, color="B91C1C")
            val_cell.number_format = "#,##0"

        widths = {1: 6, 2: 36, 3: 24, 4: 10, 5: 12, 6: 14, 7: 15, 8: 15, 9: 18}
        for ci, w in widths.items():
            if ci <= len(headers):
                ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

        output_path.parent.mkdir(parents=True, exist_ok=True)
        warning: str | None = None
        target = output_path
        try:
            wb.save(str(target))
        except PermissionError:
            stamp = datetime.now().strftime("%H%M%S")
            target = output_path.with_name(f"{output_path.stem}_{stamp}{output_path.suffix}")
            wb.save(str(target))
            warning = f"Tệp đích đang mở; đã tự lưu sang bản dự phòng {target.name}."
        return target, warning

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
