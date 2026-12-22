"""White-box unit tests for src/core (AC-01..04, Zero-I/O, Decimal-only, Invariants)."""

from __future__ import annotations

import ast
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.core.errors import (
    DEFAULT_ERROR_MESSAGES,
    DELETE_FORBIDDEN_TOKEN,
    AppError,
    ErrorCode,
)
from src.core.invoice_naming import (
    build_invoice_export_filename,
    format_invoice_code,
    next_revision_code,
    parse_invoice_code,
)
from src.core.models import (
    CartItemDTO,
    CartState,
    CreateInvoiceRequest,
    CustomerDTO,
    InvoiceItemRecordDTO,
    InvoiceRecordDTO,
    ProductDTO,
)
from src.core.pricing import (
    calc_invoice_totals,
    calc_line_cogs_and_profit,
    calc_line_total,
    calc_weighted_average_cost,
    convert_to_base_qty,
    ensure_decimal,
    format_vnd,
    round_vnd,
)
from src.core.text_normalizer import (
    build_safe_customer_slug,
    matches_search_tokens,
    normalize_vi_search,
    tokenize_vi_search,
)
from src.core.undo_stack import UndoRedoStack
from src.core.vn_currency_text import number_to_vn_words
from src.ui.state.undo_stack import UndoRedoStack as UiUndoRedoStack


def test_core_zero_io_imports() -> None:
    """Verify src/core contains Zero I/O, Qt, or DB driver imports."""
    forbidden = {
        "sqlite3",
        "pyodbc",
        "PySide6",
        "openpyxl",
        "docxtpl",
        "docx",
        "lxml",
        "os",
        "pathlib",
        "io",
    }
    core_dir = Path("src/core")
    for py_file in core_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden, f"{py_file} imports forbidden module {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden, f"{py_file} imports forbidden module {top}"


def test_normalize_vi_search_and_tokens() -> None:
    assert normalize_vi_search("Dây điện Cadisun 2x1.5 (Đỏ)") == "day dien cadisun 2x1.5 do"
    assert normalize_vi_search("  Ống nhựa   PVC Bình Minh Ø27  ") == "ong nhua pvc binh minh 27"
    assert tokenize_vi_search("27 pvc 27") == ("27", "pvc")
    assert matches_search_tokens("Ống nhựa PVC Bình Minh phi 27", "27 pvc")
    assert not matches_search_tokens("Ống nhựa PVC Bình Minh phi 27", "27 hdpe")
    assert build_safe_customer_slug("Anh Hùng Thợ Điện") == "Anh_Hung_Tho_Dien"
    assert build_safe_customer_slug(None) == "Khach_Le"
    assert build_safe_customer_slug("   ") == "Khach_Le"


def test_search_benchmark_5000_items_under_50ms() -> None:
    """AC-01: Accent-free token search over 5,000 items must complete in < 50ms."""
    catalog = [
        normalize_vi_search(f"Ống nhựa PVC Bình Minh phi {i % 90 + 16} mã {i}")
        for i in range(5000)
    ]
    start = time.perf_counter()
    tokens = tokenize_vi_search("27 binh minh")
    hits = [item for item in catalog if all(tok in item for tok in tokens)]
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert len(hits) > 0
    assert elapsed_ms < 50.0, f"Search took {elapsed_ms:.2f}ms (>= 50ms)"


@pytest.mark.parametrize(
    "amount,expected",
    [
        (0, "Không đồng"),
        (Decimal("0"), "Không đồng"),
        (50000, "Năm mươi nghìn đồng chẵn"),
        (100000, "Một trăm nghìn đồng chẵn"),
        (121000, "Một trăm hai mươi mốt nghìn đồng chẵn"),
        (125000, "Một trăm hai mươi lăm nghìn đồng chẵn"),
        (1005000, "Một triệu không trăm lẻ năm nghìn đồng chẵn"),
        (1480000, "Một triệu bốn trăm tám mươi nghìn đồng chẵn"),
        (1000000000, "Một tỷ đồng chẵn"),
        (Decimal("1250000.6"), "Một triệu hai trăm năm mươi nghìn không trăm lẻ một đồng chẵn"),
    ],
)
def test_number_to_vn_words(amount: Decimal | int, expected: str) -> None:
    assert number_to_vn_words(amount) == expected


def test_number_to_vn_words_rejects_float_and_negative() -> None:
    with pytest.raises(TypeError):
        number_to_vn_words(1000.0)  # type: ignore[arg-type]
    with pytest.raises(AppError) as exc_info:
        number_to_vn_words(Decimal("-100"))
    assert exc_info.value.code == ErrorCode.ERR_INVALID_INPUT


def test_decimal_pricing_and_forbid_float() -> None:
    with pytest.raises(TypeError):
        ensure_decimal(12.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ensure_decimal(True)  # type: ignore[arg-type]
    with pytest.raises(AppError):
        ensure_decimal("abc")

    assert round_vnd(Decimal("1250.5")) == Decimal("1251")
    assert round_vnd(Decimal("1250.4")) == Decimal("1250")
    assert convert_to_base_qty(Decimal("1.5"), Decimal("100")) == Decimal("150.00")
    assert format_vnd(Decimal("1250000")) == "1.250.000 đ"

    # Weighted average cost: (100 * 8000 + 200 * 9500) / 300 = 9000.00
    assert calc_weighted_average_cost(
        Decimal("100"), Decimal("8000"), Decimal("200"), Decimal("9500")
    ) == Decimal("9000.00")
    # Negative or zero current stock uses import cost directly
    assert calc_weighted_average_cost(
        Decimal("-5"), Decimal("8000"), Decimal("50"), Decimal("9200")
    ) == Decimal("9200.00")


def test_invoice_totals_and_cogs_invariants() -> None:
    totals = calc_invoice_totals(
        line_totals=[Decimal("110000"), Decimal("90000")],
        discount_amount=Decimal("10000"),
        vat_rate=Decimal("10"),
        paid_amount=Decimal("100000"),
    )
    assert totals.subtotal_amount == Decimal("200000")
    assert totals.vat_amount == Decimal("19000")
    assert totals.total_amount == Decimal("209000")
    assert totals.debt_amount == Decimal("109000")
    assert totals.payment_status == "PARTIAL"

    cogs, profit = calc_line_cogs_and_profit(
        quantity=Decimal("1.5"),
        conversion_rate=Decimal("100"),
        cost_price_at_sale=Decimal("8500"),
        line_total=Decimal("1575000"),
    )
    assert cogs == Decimal("1275000")
    assert profit == Decimal("300000")


def test_pydantic_dtos_strict_decimal_and_cart_state() -> None:
    with pytest.raises(ValidationError):
        CartItemDTO(
            product_id=1,
            sku="DAY-01",
            product_name="Dây điện",
            unit_name="mét",
            quantity=1.5,  # type: ignore[arg-type]
            unit_price=Decimal("10000"),
        )

    item_m = CartItemDTO(
        product_id=1,
        sku="DAY-01",
        product_name="Dây điện Cadisun",
        unit_name="mét",
        conversion_rate=Decimal("1"),
        quantity=Decimal("10"),
        unit_price=Decimal("11000"),
        ref_cost_base=Decimal("8500"),
    )
    with pytest.raises(ValidationError):
        item_m.quantity = Decimal("20")  # type: ignore[misc]

    # Duplicate key (product_id, unit_name) merges; different unit stays separate
    state = CartState()
    state = state.add_or_merge_item(item_m)
    state = state.add_or_merge_item(item_m.model_copy(update={"quantity": Decimal("5")}))
    assert len(state.items) == 1
    assert state.items[0].quantity == Decimal("15")

    item_roll = item_m.model_copy(
        update={
            "unit_name": "Cuộn",
            "conversion_rate": Decimal("100"),
            "quantity": Decimal("1"),
            "unit_price": Decimal("1050000"),
        }
    )
    state = state.add_or_merge_item(item_roll)
    assert len(state.items) == 2
    assert state.subtotal_amount == Decimal("1215000")

    with pytest.raises(ValidationError):
        CreateInvoiceRequest(
            paid_amount=Decimal("0"),
            items=(),
        )
    with pytest.raises(ValidationError):
        CreateInvoiceRequest(
            discount_amount=Decimal("2000000"),
            paid_amount=Decimal("0"),
            items=(item_m,),
        )

    req = CreateInvoiceRequest(
        customer_id=2,
        discount_amount=Decimal("15000"),
        vat_rate=Decimal("0"),
        paid_amount=Decimal("1200000"),
        items=state.items,
    )
    assert req.compute_totals().payment_status == "PAID"

    # Auto search_text / search_name generation
    prod = ProductDTO(
        sku="ONG-27",
        category_id=2,
        name="Ống PVC Bình Minh 27",
        base_unit="cây",
        current_cost=Decimal("36000"),
        selling_price=Decimal("46000"),
    )
    assert prod.search_text == "ong 27 ong pvc binh minh 27"
    cust = CustomerDTO(full_name="Anh Hùng Thợ Điện")
    assert cust.search_name == "anh hung tho dien"


def test_invoice_record_invariants_and_naming() -> None:
    code = format_invoice_code(date(2026, 12, 15), 14)
    assert code == "HD-20261215-0014"
    rev1, v2 = next_revision_code(code)
    assert (rev1, v2) == ("HD-20261215-0014-R1", 2)
    rev2, v3 = next_revision_code(rev1)
    assert (rev2, v3) == ("HD-20261215-0014-R2", 3)
    parsed = parse_invoice_code(rev2)
    assert parsed is not None and parsed.daily_seq == 14 and parsed.revision_no == 2
    assert (
        build_invoice_export_filename(rev1, "Anh Hùng Thợ Điện", "docx")
        == "Anh_Hung_Tho_Dien_15-12-2026_R1.docx"
    )
    assert (
        build_invoice_export_filename(code, "Anh Hùng Thợ Điện", "xlsx")
        == "Anh_Hung_Tho_Dien_15-12-2026.xlsx"
    )
    assert (
        build_invoice_export_filename(code, None, "docx", sale_date=date(2026, 12, 22))
        == "Khach_Le_22-12-2026.docx"
    )

    line = InvoiceItemRecordDTO(
        product_id=1,
        product_name_snapshot="Dây điện Cadisun",
        unit_name_snapshot="mét",
        conversion_rate=Decimal("1"),
        quantity=Decimal("2"),
        unit_price=Decimal("11000"),
        cost_price_at_sale=Decimal("8500"),
        line_total=calc_line_total(Decimal("2"), Decimal("11000")),
    )
    inv = InvoiceRecordDTO(
        invoice_code=code,
        subtotal_amount=Decimal("22000"),
        total_amount=Decimal("22000"),
        paid_amount=Decimal("22000"),
        items=(line,),
    )
    assert inv.record_status == "ACTIVE"


def test_error_codes_and_undo_redo_stack_50_steps() -> None:
    assert len(ErrorCode) == 9
    for code in ErrorCode:
        assert code in DEFAULT_ERROR_MESSAGES
    assert DELETE_FORBIDDEN_TOKEN == "DELETE_FORBIDDEN"
    assert UiUndoRedoStack is UndoRedoStack

    stack: UndoRedoStack[CartState] = UndoRedoStack(CartState(), max_steps=50)
    for step in range(1, 61):
        stack.push(CartState(note=f"step-{step}"))

    assert stack.undo_count == 50
    assert stack.current.note == "step-60"
    assert stack.undo().note == "step-59"
    assert stack.redo().note == "step-60"

    for _ in range(55):
        stack.undo()
    assert not stack.can_undo
    assert stack.current.note == "step-10"
