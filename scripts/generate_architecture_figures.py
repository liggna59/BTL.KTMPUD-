"""Generate 14 ET3260 course-aligned diagrams with automated zero-crossing verification."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path("deliverables/assets/figures")
REPORT_IMG_DIR = Path("deliverables/report_latex/images")
SLIDES_IMG_DIR = Path("deliverables/slides_latex/images")

# 2x supersampled 16:9 canvas -> saved at 1600x900 with LANCZOS
CW, CH = 3200, 1800

NAVY = "#00338D"
NAVY_DARK = "#002266"
RED = "#BA0C2F"
RED_BG = "#FEE2E2"
TEAL = "#0F766E"
TEAL_BG = "#CCFBF1"
BLUE_BG = "#E0F2FE"
PURPLE = "#6D28D9"
PURPLE_BG = "#EDE9FE"
AMBER = "#B45309"
AMBER_BG = "#FEF3C7"
SLATE_BG = "#F8FAFC"
CARD_BG = "#FFFFFF"
BORDER = "#CBD5E1"
DARK = "#0F172A"
MUTED = "#475569"
GREEN = "#15803D"
GREEN_BG = "#DCFCE7"


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    win_fonts = Path(r"C:\Windows\Fonts")
    return ImageFont.truetype(str(win_fonts / name), size)


F_H1 = _font("segoeuib.ttf", 42)
F_SUB = _font("segoeui.ttf", 24)
F_H2 = _font("segoeuib.ttf", 28)
F_B = _font("segoeuib.ttf", 23)
F_SM_B = _font("segoeuib.ttf", 20)
F_SM = _font("segoeui.ttf", 20)
F_XS_B = _font("segoeuib.ttf", 18)
F_XS = _font("segoeui.ttf", 18)
F_MONO_B = _font("consolab.ttf", 19)
F_MONO = _font("consola.ttf", 18)


def _rects_overlap(
    a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 0
) -> bool:
    return not (
        a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1]
    )


def _seg_hits_rect(
    p1: tuple[int, int],
    p2: tuple[int, int],
    r: tuple[int, int, int, int],
    shrink: int = 4,
) -> bool:
    """Return True if an axis-aligned or general segment crosses strictly inside rect."""
    rx1, ry1, rx2, ry2 = r[0] + shrink, r[1] + shrink, r[2] - shrink, r[3] - shrink
    if rx1 >= rx2 or ry1 >= ry2:
        return False
    x1, y1 = p1
    x2, y2 = p2
    if max(x1, x2) <= rx1 or min(x1, x2) >= rx2 or max(y1, y2) <= ry1 or min(y1, y2) >= ry2:
        return False
    if x1 == x2:
        return rx1 < x1 < rx2 and min(y1, y2) < ry2 and max(y1, y2) > ry1
    if y1 == y2:
        return ry1 < y1 < ry2 and min(x1, x2) < rx2 and max(x1, x2) > rx1
    steps = max(12, int(max(abs(x2 - x1), abs(y2 - y1)) / 20))
    for k in range(1, steps):
        t = k / steps
        px = x1 + (x2 - x1) * t
        py = y1 + (y2 - y1) * t
        if rx1 < px < rx2 and ry1 < py < ry2:
            return True
    return False


def _segs_intersect(
    a1: tuple[int, int],
    a2: tuple[int, int],
    b1: tuple[int, int],
    b2: tuple[int, int],
) -> bool:
    """Check strict interior crossing or non-endpoint collinear overlap between two segments."""
    if max(a1[0], a2[0]) < min(b1[0], b2[0]) or max(b1[0], b2[0]) < min(a1[0], a2[0]):
        return False
    if max(a1[1], a2[1]) < min(b1[1], b2[1]) or max(b1[1], b2[1]) < min(a1[1], a2[1]):
        return False

    # Collinear vertical
    if a1[0] == a2[0] == b1[0] == b2[0]:
        lo = max(min(a1[1], a2[1]), min(b1[1], b2[1]))
        hi = min(max(a1[1], a2[1]), max(b1[1], b2[1]))
        return hi - lo > 6
    # Collinear horizontal
    if a1[1] == a2[1] == b1[1] == b2[1]:
        lo = max(min(a1[0], a2[0]), min(b1[0], b2[0]))
        hi = min(max(a1[0], a2[0]), max(b1[0], b2[0]))
        return hi - lo > 6

    def cross(p: tuple[int, int], q: tuple[int, int], r: tuple[int, int]) -> int:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    c1 = cross(a1, a2, b1)
    c2 = cross(a1, a2, b2)
    c3 = cross(b1, b2, a1)
    c4 = cross(b1, b2, a2)
    return (c1 * c2 < 0) and (c3 * c4 < 0)


@dataclass
class _EdgeRecord:
    pts: list[tuple[int, int]]
    src_node: str | None
    dst_node: str | None
    group_id: str | None


@dataclass
class LayoutScene:
    """Canvas wrapper enforcing house-style geometry (0 node overlap, 0 edge crossings)."""

    name: str
    img: Image.Image
    draw: ImageDraw.ImageDraw
    nodes: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    pills: list[tuple[str, tuple[int, int, int, int], bool]] = field(default_factory=list)
    edges: list[_EdgeRecord] = field(default_factory=list)

    def register_node(self, node_id: str, box: tuple[int, int, int, int]) -> None:
        self.nodes[node_id] = box

    def register_pill(
        self,
        label: str,
        box: tuple[int, int, int, int],
        *,
        on_edge: bool = True,
    ) -> None:
        self.pills.append((label, box, on_edge))

    def register_edge(
        self,
        pts: list[tuple[int, int]],
        *,
        src_node: str | None = None,
        dst_node: str | None = None,
        group_id: str | None = None,
    ) -> None:
        self.edges.append(
            _EdgeRecord(pts=pts, src_node=src_node, dst_node=dst_node, group_id=group_id)
        )

    def verify_no_collisions(self) -> None:
        node_items = list(self.nodes.items())
        for i, (id_a, box_a) in enumerate(node_items):
            for id_b, box_b in node_items[i + 1 :]:
                if _rects_overlap(box_a, box_b, pad=2):
                    raise AssertionError(f"[{self.name}] Node overlap: {id_a} vs {id_b}")

        for i, (lbl_a, box_a, _) in enumerate(self.pills):
            for lbl_b, box_b, _ in self.pills[i + 1 :]:
                if _rects_overlap(box_a, box_b, pad=2):
                    raise AssertionError(f"[{self.name}] Pill overlap: {lbl_a!r} vs {lbl_b!r}")
            for nid, nbox in node_items:
                if _rects_overlap(box_a, nbox, pad=1):
                    raise AssertionError(f"[{self.name}] Pill {lbl_a!r} hits node {nid}")

        for e_idx, edge in enumerate(self.edges):
            for p1, p2 in zip(edge.pts, edge.pts[1:], strict=False):
                for nid, nbox in node_items:
                    if nid in (edge.src_node, edge.dst_node):
                        continue
                    if _seg_hits_rect(p1, p2, nbox, shrink=5):
                        raise AssertionError(
                            f"[{self.name}] Edge #{e_idx} ({edge.src_node}->{edge.dst_node}) "
                            f"segment {p1}->{p2} crosses node {nid} {nbox}"
                        )

        for i, ea in enumerate(self.edges):
            for j, eb in enumerate(self.edges[i + 1 :], start=i + 1):
                if ea.group_id and ea.group_id == eb.group_id:
                    continue
                for a1, a2 in zip(ea.pts, ea.pts[1:], strict=False):
                    for b1, b2 in zip(eb.pts, eb.pts[1:], strict=False):
                        if _segs_intersect(a1, a2, b1, b2):
                            raise AssertionError(
                                f"[{self.name}] Edge crossing #{i} ({a1}->{a2}) "
                                f"vs #{j} ({b1}->{b2})"
                            )


def _new_scene(name: str, title: str, subtitle: str) -> LayoutScene:
    img = Image.new("RGB", (CW, CH), SLATE_BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, CW, 114], fill=NAVY)
    draw.rectangle([0, 114, CW, 122], fill=RED)
    draw.text((64, 22), title, font=F_H1, fill="#FFFFFF")
    draw.text((64, 74), subtitle, font=F_SUB, fill="#DBEAFE")
    draw.text(
        (CW - 64, 1752),
        "ElectroFlow POS v1.0 | Học phần ET3260 — Trường Điện - Điện tử, ĐHBK Hà Nội",
        font=F_XS,
        fill=MUTED,
        anchor="ra",
    )
    return LayoutScene(name=name, img=img, draw=draw)


def _save_scene(scene: LayoutScene, filename: str) -> Path:
    scene.verify_no_collisions()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / filename
    resized = scene.img.resize((1600, 900), Image.Resampling.LANCZOS)
    resized.save(out_path, format="PNG", optimize=True)
    return out_path


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_w: int,
) -> list[str]:
    lines: list[str] = []
    for raw in text.split("\n"):
        if not raw.strip():
            lines.append("")
            continue
        words = raw.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if draw.textlength(cand, font=font) <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines or [""]


def _draw_wrapped(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
    align: str = "center",
    pad: int = 16,
    line_gap: int = 6,
) -> None:
    x1, y1, x2, y2 = box
    lines = _wrap(draw, text, font, max(60, (x2 - x1) - 2 * pad))
    line_h = font.getbbox("Ag")[3] - font.getbbox("Ag")[1] + line_gap
    total_h = len(lines) * line_h - line_gap
    y = y1 + max(pad, ((y2 - y1) - total_h) // 2)
    for ln in lines:
        if align == "center":
            cx = (x1 + x2) // 2
            draw.text((cx, y), ln, font=font, fill=fill, anchor="ma")
        else:
            draw.text((x1 + pad, y), ln, font=font, fill=fill)
        y += line_h


def _card(
    scene: LayoutScene,
    node_id: str,
    box: tuple[int, int, int, int],
    title: str,
    body: str,
    hdr_fill: str,
    body_fill: str = CARD_BG,
    border: str | None = None,
    hdr_h: int = 46,
    body_align: str = "left",
    title_font: ImageFont.FreeTypeFont = F_SM_B,
    body_font: ImageFont.FreeTypeFont = F_SM,
) -> tuple[int, int, int, int]:
    scene.register_node(node_id, box)
    x1, y1, x2, y2 = box
    b_col = border or hdr_fill
    draw = scene.draw
    draw.rounded_rectangle([x1, y1, x2, y2], radius=14, fill=body_fill, outline=b_col, width=4)
    draw.rounded_rectangle([x1, y1, x2, y1 + hdr_h], radius=14, fill=hdr_fill)
    draw.rectangle([x1, y1 + hdr_h - 14, x2, y1 + hdr_h], fill=hdr_fill)
    draw.text(
        ((x1 + x2) // 2, y1 + hdr_h // 2), title, font=title_font, fill="#FFFFFF", anchor="mm"
    )
    if body:
        _draw_wrapped(
            draw,
            (x1, y1 + hdr_h, x2, y2),
            body,
            body_font,
            DARK,
            align=body_align,
            pad=14,
            line_gap=6,
        )
    return box


def _dashed_line(
    draw: ImageDraw.ImageDraw,
    p1: tuple[int, int],
    p2: tuple[int, int],
    fill: str,
    width: int = 4,
    dash: int = 16,
    gap: int = 12,
) -> None:
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    dist = max(1.0, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(x1 + ux * pos, y1 + uy * pos), (x1 + ux * end, y1 + uy * end)],
            fill=fill,
            width=width,
        )
        pos += dash + gap


def _arrow(
    scene: LayoutScene,
    pts: list[tuple[int, int]],
    fill: str = DARK,
    width: int = 4,
    dashed: bool = False,
    head_start: bool = False,
    head_end: bool = True,
    src_node: str | None = None,
    dst_node: str | None = None,
    group_id: str | None = None,
) -> None:
    scene.register_edge(pts, src_node=src_node, dst_node=dst_node, group_id=group_id)
    draw = scene.draw
    for a, b in zip(pts, pts[1:], strict=False):
        if dashed:
            _dashed_line(draw, a, b, fill, width=width)
        else:
            draw.line([a, b], fill=fill, width=width)

    def draw_head(tip: tuple[int, int], tail: tuple[int, int]) -> None:
        dx, dy = tip[0] - tail[0], tip[1] - tail[1]
        dist = max(1.0, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / dist, dy / dist
        px, py = -uy, ux
        sz, w = 18, 9
        p1 = (tip[0] - ux * sz + px * w, tip[1] - uy * sz + py * w)
        p2 = (tip[0] - ux * sz - px * w, tip[1] - uy * sz - py * w)
        draw.polygon([tip, p1, p2], fill=fill)

    if head_end and len(pts) >= 2:
        draw_head(pts[-1], pts[-2])
    if head_start and len(pts) >= 2:
        draw_head(pts[0], pts[1])


def _pill(
    scene: LayoutScene,
    cx: int,
    cy: int,
    text: str,
    bg: str,
    fg: str,
    border: str | None = None,
    font: ImageFont.FreeTypeFont = F_XS,
    px: int = 13,
    py: int = 6,
    *,
    register: bool = True,
) -> tuple[int, int, int, int]:
    tw = int(scene.draw.textlength(text, font=font))
    bh = font.getbbox("Ag")[3] - font.getbbox("Ag")[1]
    box = (cx - tw // 2 - px, cy - bh // 2 - py, cx + tw // 2 + px, cy + bh // 2 + py)
    scene.draw.rounded_rectangle(list(box), radius=10, fill=bg, outline=border or bg, width=2)
    scene.draw.text((cx, cy), text, font=font, fill=fg, anchor="mm")
    if register:
        scene.register_pill(text, box, on_edge=True)
    return box


def _actor(
    scene: LayoutScene,
    node_id: str,
    cx: int,
    cy: int,
    label: str,
    sub: str,
    color: str = NAVY,
) -> tuple[int, int, int, int]:
    draw = scene.draw
    draw.ellipse([cx - 30, cy - 102, cx + 30, cy - 42], fill=CARD_BG, outline=color, width=5)
    draw.line([(cx, cy - 42), (cx, cy + 28)], fill=color, width=5)
    draw.line([(cx - 44, cy - 20), (cx + 44, cy - 20)], fill=color, width=5)
    draw.line([(cx, cy + 28), (cx - 34, cy + 84)], fill=color, width=5)
    draw.line([(cx, cy + 28), (cx + 34, cy + 84)], fill=color, width=5)
    _draw_wrapped(draw, (cx - 175, cy + 92, cx + 175, cy + 162), label, F_SM_B, color, pad=2)
    if sub:
        _draw_wrapped(draw, (cx - 175, cy + 158, cx + 175, cy + 216), sub, F_XS, MUTED, pad=2)
    box = (cx - 160, cy - 108, cx + 160, cy + 216)
    scene.register_node(node_id, box)
    return box


def _oval(
    scene: LayoutScene,
    node_id: str,
    cx: int,
    cy: int,
    rx: int,
    ry: int,
    text: str,
    fill: str,
    border: str,
    font: ImageFont.FreeTypeFont = F_XS_B,
) -> tuple[int, int, int, int]:
    box = (cx - rx, cy - ry, cx + rx, cy + ry)
    scene.register_node(node_id, box)
    scene.draw.ellipse(box, fill=fill, outline=border, width=4)
    _draw_wrapped(
        scene.draw,
        (cx - rx + 24, cy - ry + 8, cx + rx - 24, cy + ry - 8),
        text,
        font,
        DARK,
    )
    return box


def _sharp_box(
    scene: LayoutScene,
    node_id: str,
    box: tuple[int, int, int, int],
    text: str,
    fill: str,
    border: str,
    font: ImageFont.FreeTypeFont = F_SM_B,
    text_fill: str = DARK,
    shadow: bool = False,
    pad: int = 12,
    border_w: int = 3,
) -> tuple[int, int, int, int]:
    """Draw a classic sharp-cornered diagram rectangle (BPC, DFD Entity, Structure Chart)."""
    scene.register_node(node_id, box)
    x1, y1, x2, y2 = box
    draw = scene.draw
    if shadow:
        draw.rectangle([x1 + 8, y1 + 8, x2 + 8, y2 + 8], fill="#CBD5E1")
    draw.rectangle([x1, y1, x2, y2], fill=fill, outline=border, width=border_w)
    _draw_wrapped(draw, box, text, font, text_fill, align="center", pad=pad, line_gap=5)
    return box


def _diamond(
    scene: LayoutScene,
    node_id: str,
    cx: int,
    cy: int,
    rx: int,
    ry: int,
    text: str,
    fill: str = AMBER_BG,
    border: str = AMBER,
    font: ImageFont.FreeTypeFont = F_XS,
) -> tuple[int, int, int, int]:
    box = (cx - rx, cy - ry, cx + rx, cy + ry)
    scene.register_node(node_id, box)
    pts = [(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]
    scene.draw.polygon(pts, fill=fill, outline=border)
    scene.draw.line(pts + [pts[0]], fill=border, width=4)
    _draw_wrapped(
        scene.draw,
        (cx - rx + 32, cy - ry + 14, cx + rx - 32, cy + ry - 14),
        text,
        font,
        DARK,
    )
    return box


# ------------------------------------------------------------------------------
# FIG 01: INCREMENTAL STAIRCASE (CH.1 S17) + SYSTEM ENG (S48-49) + 4P/CD
# ------------------------------------------------------------------------------
def gen_fig01_incremental_4p() -> Path:
    sc = _new_scene(
        "fig01",
        "TIẾN TRÌNH PHÁT TRIỂN TĂNG DẦN (M1–M4), KỸ THUẬT HỆ THỐNG & QUẢN TRỊ 4P",
        "Theo Slide Chương 1 (S17, S48–49): Mô hình Tăng dần bậc thang theo Thời gian + "
        "Kỹ thuật Hệ thống (BPE -> SPE) & Nhóm CD",
    )

    # Outer staircase container with L-axes (Pressman Slide 17 style)
    sc.draw.rounded_rectangle([65, 145, 3135, 1215], radius=16, fill=CARD_BG, outline=NAVY, width=4)
    # Axes
    sc.draw.line([(105, 175), (105, 1145)], fill=DARK, width=5)
    _arrow(sc, [(105, 1145), (3085, 1145)], DARK, 5, group_id="axes")
    sc.draw.text(
        (1600, 1180),
        "Trục thời gian thực hiện (Calendar Time — ET3260 Slide Chương 1, Trang 17)",
        font=F_SM_B,
        fill=DARK,
        anchor="mm",
    )

    # Top-left oval encompassing System Eng -> Increment 1 Analysis & Design (Slide 17)
    sc.draw.ellipse([415, 165, 815, 425], fill=SLATE_BG, outline=NAVY, width=4)
    sc.draw.text(
        (615, 200),
        "Kỹ thuật Hệ thống (BPE -> SPE)",
        font=F_XS_B,
        fill=NAVY,
        anchor="mm",
    )
    # Top-right BPE -> SPE -> MoSCoW summary card
    _card(
        sc,
        "sys_eng",
        (1955, 175, 3090, 415),
        "CHUẨN BỊ HỆ THỐNG & LỌC PHẠM VI (S48–49)",
        "• BPE (N=22, Nghệ An): 72,7% sổ giấy, 95,5% mua đứt -> chốt 5 nguyên tắc Local-First.\n"
        "• SPE & MoSCoW: Chốt 5 khối MVP (F1–F5), bỏ RBAC UI (22,7%), tách AI OCR sang v2.0.\n"
        "• Phản hồi Bản mẫu (Prototyping): Thử nghiệm cùng chủ quầy ở mỗi cuối vòng.",
        NAVY,
        BLUE_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )

    increments = [
        (
            "m1",
            435,
            238,
            NAVY,
            BLUE_BG,
            "Vòng tăng trưởng 1 (M1)",
            "Bàn giao M1: Core Zero I/O + CSDL 3NF\n(DCL DENY DELETE, 25 Unit Tests PASS)",
        ),
        (
            "m2",
            785,
            462,
            TEAL,
            TEAL_BG,
            "Vòng tăng trưởng 2 (M2)",
            "Bàn giao M2: Hạ tầng VietQR/Word/Excel/XML\n(.efbak AES-GCM, Ed25519, 6 Int Tests)",
        ),
        (
            "m3",
            1135,
            686,
            AMBER,
            AMBER_BG,
            "Vòng tăng trưởng 3 (M3)",
            "Bàn giao M3: Bản mẫu PySide6 (MainWindow\n5 màn hình QSS >=14px, 11 UI Tests)",
        ),
        (
            "m4",
            1485,
            910,
            RED,
            RED_BG,
            "Vòng tăng trưởng 4 (M4)",
            "Bàn giao M4: Hệ thống hoàn chỉnh (.exe 188,73 MB\n"
            "48/48 Tests PASS, Sẵn sàng Field Test)",
        ),
    ]
    phases = ("Phân tích", "Thiết kế", "Mã hóa", "Kiểm thử")
    for idx, (mid, sx, cy, col, bg, lbl, deliv) in enumerate(increments):
        sc.draw.text((sx - 22, cy + 45), lbl, font=F_SM_B, fill=col, anchor="ra")
        p_boxes = []
        for pi, pname in enumerate(phases):
            px1 = sx + pi * 195
            pbox = _sharp_box(
                sc,
                f"{mid}_p{pi}",
                (px1, cy, px1 + 162, cy + 92),
                pname,
                bg,
                col,
                font=F_XS_B,
                shadow=True,
                pad=6,
            )
            p_boxes.append((f"{mid}_p{pi}", pbox))
            if pi > 0:
                _arrow(
                    sc,
                    [(p_boxes[pi - 1][1][2], cy + 46), (pbox[0], cy + 46)],
                    col,
                    4,
                    src_node=p_boxes[pi - 1][0],
                    dst_node=f"{mid}_p{pi}",
                    group_id=f"inc_{idx}",
                )
        dx1 = sx + 4 * 195
        dbox = _sharp_box(
            sc,
            f"{mid}_deliv",
            (dx1, cy - 12, min(3095, dx1 + 610), cy + 104),
            deliv,
            CARD_BG,
            col,
            font=F_XS_B,
            pad=10,
        )
        _arrow(
            sc,
            [(p_boxes[-1][1][2], cy + 46), (dbox[0], cy + 46)],
            col,
            4,
            src_node=p_boxes[-1][0],
            dst_node=f"{mid}_deliv",
            group_id=f"inc_{idx}",
        )

    # Bottom Band: 4P Governance & CD Team
    sc.draw.rounded_rectangle(
        [65, 1250, 3135, 1715], radius=16, fill=CARD_BG, outline=GREEN, width=4
    )
    sc.draw.text(
        (1600, 1288),
        "QUẢN TRỊ DỰ ÁN THEO 4P & ĐỘI NHÓM PHI TẬP TRUNG CÓ KIỂM SOÁT (CD)",
        font=F_H2,
        fill=GREEN,
        anchor="mm",
    )
    four_p = [
        (
            "p1",
            "1. People (Nhóm CD — 6 SV)",
            NAVY,
            BLUE_BG,
            "• 1 Trưởng nhóm điều phối tích hợp & review.\n"
            "• Nhóm đôi phụ trách Core/DB, Services, UI, QA.\n"
            "• Xử lý xung đột tập trung tại nhánh develop.",
        ),
        (
            "p2",
            "2. Product (Phạm vi MVP)",
            TEAL,
            TEAL_BG,
            "• Khóa phạm vi 5 phân hệ cốt lõi (F1–F5).\n"
            "• Ngăn phình phạm vi bằng MoSCoW (>=70%)\n"
            "  và tách AI OCR / Barcode sang v2.0.",
        ),
        (
            "p3",
            "3. Process (Git 8 bước)",
            PURPLE,
            PURPLE_BG,
            "• Phân nhánh: main, develop, feature/*, hotfix/*.\n"
            "• Conventional Commits + tuân thủ 8 Skills\n"
            "  đã khóa trong GEMINI.md.",
        ),
        (
            "p4",
            "4. Project (Kiểm soát Rủi ro)",
            GREEN,
            GREEN_BG,
            "• Cổng chất lượng mỗi Milestone: ruff 0 lỗi,\n"
            "  pytest 100% PASS, AST Zero-I/O check.\n"
            "• Đáp ứng đầy đủ chuẩn đầu ra CLO1–CLO5.",
        ),
    ]
    for i, (pid, t, c, bg, b) in enumerate(four_p):
        x1 = 105 + i * 765
        _card(
            sc,
            pid,
            (x1, 1325, x1 + 700, 1680),
            t,
            b,
            c,
            bg,
            body_align="left",
            hdr_h=42,
            body_font=F_XS,
        )

    return _save_scene(sc, "fig01_incremental_4p_process.png")


# ------------------------------------------------------------------------------
# FIG 02: BPC 3-LEVEL FUNCTIONAL HIERARCHY (SLIDE CH.2A S25 & S28 EXACT STYLE)
# ------------------------------------------------------------------------------
def gen_fig02_bpc() -> Path:
    sc = _new_scene(
        "fig02",
        "BIỂU ĐỒ PHÂN CẤP CHỨC NĂNG (BPC 3 MỨC — KHỚP 1-1 MENU MAINWINDOW)",
        "Theo Slide Chương 2a (S25, S28): Hình chữ nhật sắc cạnh, quan hệ bao hàm tĩnh "
        "(đường cây KHÔNG mũi tên) & đánh dấu Mức 0 / Mức 1 / Mức 2",
    )

    _sharp_box(
        sc,
        "root",
        (820, 160, 2260, 285),
        "Quản lý Bán hàng, Kho Vật tư & Hóa đơn ElectroFlow POS v1.0",
        BLUE_BG,
        NAVY,
        font=F_H2,
        text_fill=NAVY,
        border_w=4,
    )

    pillars = [
        (
            "1. Bán hàng tại quầy\n(PosScreen — F1, F2)",
            NAVY,
            BLUE_BG,
            [
                "Tìm nhanh không dấu [F2]\n(tách token AND, < 50ms)",
                "Quản lý giỏ hàng & trùng ĐVT\n(DuplicateDialog, Undo 50)",
                "Ẩn/hiện giá vốn [Ctrl+H],\nchiết khấu, VAT & ghi nợ",
                "Chốt đơn ACID, chụp giá vốn\n& xuất Excel/Word + VietQR",
            ],
        ),
        (
            "2. Kho hàng & Vật tư\n(InventoryScreen — F4)",
            PURPLE,
            PURPLE_BG,
            [
                "Tra cứu & cảnh báo đỏ\nhàng tồn <= định mức tối thiểu",
                "Thêm/sửa vật tư & ĐVT\nquy đổi (1 Cuộn = 100 mét)",
                "Nhập lô tính Giá vốn BQ\n& điều chỉnh kiểm kê (ADJUST)",
                "Nhập Excel 7 cột kèm\nPreview & Commit ACID",
            ],
        ),
        (
            "3. Hóa đơn cũ\n(HistoryScreen — F5)",
            TEAL,
            TEAL_BG,
            [
                "Tra cứu đa tiêu chí (<100ms)\n& xem chi tiết Snapshot",
                "Sửa Tạo bản mới -R1\n(mặc định, gốc -> REPLACED)",
                "Sửa Lưu đè (cấm xóa dòng)\n& Hủy mềm (CANCELLED)",
                "Xuất lại chứng từ 1-click\n(hoạt động cả khi Read-Only)",
            ],
        ),
        (
            "4. Thuế & Lợi nhuận\n(ReportTaxScreen — F3)",
            GREEN,
            GREEN_BG,
            [
                "Tổng hợp Doanh thu, Giá vốn,\nLãi gộp (chỉ HĐ ACTIVE)",
                "Xuất Excel Thuế 2 Sheet\n(Sheet 1 12 cột không lộ vốn)",
                "Xuất bảng kê XML UTF-8\n<BangKeBanRa> (lxml)",
                "Gạch nợ Khách/Thợ FIFO\n& xuất đối chiếu Word/Excel",
            ],
        ),
        (
            "5. Sao lưu & Cài đặt\n(SettingsScreen — SEC)",
            RED,
            RED_BG,
            [
                "Cấu hình thông tin cửa hàng\n& tài khoản VietQR",
                "Sao lưu nóng .efbak mã hóa\nAES-256-GCM (+ Drive)",
                "Khôi phục .efbak kèm tự\nsinh tệp safety_backup",
                "Kiểm tra MachineID & nạp\nlicense.key Ed25519 offline",
            ],
        ),
    ]

    bus_y = 355
    _arrow(
        sc, [(1540, 285), (1540, bus_y)], NAVY, 4, head_end=False, src_node="root", group_id="tree"
    )
    _arrow(sc, [(345, bus_y), (2735, bus_y)], NAVY, 4, head_end=False, group_id="tree")

    for i, (mtitle, col, bg, leaves) in enumerate(pillars):
        x1 = 70 + i * 595
        x2 = x1 + 545
        cx = (x1 + x2) // 2
        nid_l1 = f"p_{i}"
        _arrow(
            sc, [(cx, bus_y), (cx, 415)], col, 4, head_end=False, dst_node=nid_l1, group_id="tree"
        )
        _sharp_box(
            sc,
            nid_l1,
            (x1, 415, x2, 535),
            mtitle,
            bg,
            col,
            font=F_SM_B,
            text_fill=col,
            border_w=4,
        )
        # Vertical spine with ticks to leaves (identical to Slide 25 & 28)
        spine_x = x1 + 24
        _arrow(sc, [(spine_x, 535), (spine_x, 1455)], col, 4, head_end=False, group_id=f"sp_{i}")
        for j, leaf in enumerate(leaves):
            ly1 = 605 + j * 255
            ly2 = ly1 + 190
            mid_y = (ly1 + ly2) // 2
            lid = f"l_{i}_{j}"
            _arrow(
                sc,
                [(spine_x, mid_y), (x1 + 68, mid_y)],
                col,
                4,
                head_end=False,
                dst_node=lid,
                group_id=f"sp_{i}",
            )
            _sharp_box(
                sc,
                lid,
                (x1 + 68, ly1, x2, ly2),
                leaf,
                CARD_BG,
                col,
                font=F_SM,
                text_fill=DARK,
                border_w=3,
            )

    # Right-margin tier brackets & labels (Mức 0, Mức 1, Mức 2 — exact Slide 25 convention)
    for label, y1, y2, col in (
        ("Mức 0", 160, 285, NAVY),
        ("Mức 1", 415, 535, TEAL),
        ("Mức 2", 605, 1560, DARK),
    ):
        bx = 3035
        sc.draw.line([(bx, y1), (bx + 18, y1), (bx + 18, y2), (bx, y2)], fill=col, width=4)
        sc.draw.text((3115, (y1 + y2) // 2), label, font=F_SM_B, fill=col, anchor="mm")

    _pill(
        sc,
        1540,
        1665,
        "Quy ước BPC (Slide Ch.2a): Đường nối không mũi tên chỉ quan hệ bao hàm tĩnh; "
        "5 nhánh Mức 1 khớp 1-1 menu MainWindow",
        BLUE_BG,
        NAVY,
        NAVY,
        F_SM_B,
        register=False,
    )

    return _save_scene(sc, "fig02_bpc_hierarchy.png")


# ------------------------------------------------------------------------------
# FIG 03: USE CASE OVERVIEW (NO INCLUDE/EXTEND PER USER REQUEST — 0 CROSSINGS)
# ------------------------------------------------------------------------------
def gen_fig03_usecase() -> Path:
    """Build clean 3-column UML Use Case diagram without include/extend."""
    sc = _new_scene(
        "fig03",
        "SƠ ĐỒ USE CASE TỔNG QUÁT HỆ THỐNG ELECTROFLOW POS v1.0",
        "Bố cục 3 cột đơn giản, rõ ràng (Tác nhân chính | 6 Use Case cốt lõi | "
        "Tác nhân ngoài) — không dùng extend/include",
    )

    sc.draw.rounded_rectangle(
        [640, 150, 2360, 1710], radius=22, fill=CARD_BG, outline=NAVY, width=5
    )
    sc.draw.rounded_rectangle([640, 150, 2360, 214], radius=22, fill=NAVY)
    sc.draw.rectangle([640, 190, 2360, 214], fill=NAVY)
    sc.draw.text(
        (1500, 182),
        "Hệ thống Quản lý Bán hàng & Kho ElectroFlow POS v1.0 (Local-First)",
        font=F_H2,
        fill="#FFFFFF",
        anchor="mm",
    )

    # Left primary actor
    _actor(sc, "act_owner", 270, 900, "Chủ cửa hàng", "(Thu ngân / Thủ kho)", NAVY)

    # 3 External right actors aligned strictly top-to-bottom without crossings
    _actor(sc, "act_cust", 2855, 455, "Khách lẻ / Thợ thầu", "(Mua hàng & Trả nợ FIFO)", TEAL)
    _actor(
        sc,
        "act_tax",
        2855,
        925,
        "Cơ quan Thuế",
        "(Nhận Bảng kê Excel / XML)",
        GREEN,
    )
    _actor(
        sc,
        "act_bak",
        2855,
        1465,
        "Kho Sao lưu .efbak\n& Google Drive",
        "(AES-256-GCM / Ed25519)",
        PURPLE,
    )

    # 6 Core Use Case ovals inside system boundary
    use_cases = [
        ("uc1", 340, "UC1: Lập hóa đơn bán lẻ POS & Tìm không dấu (F1)", BLUE_BG, NAVY),
        ("uc2", 575, "UC2: Xuất Phiếu bán hàng Word / Excel & VietQR (F2)", BLUE_BG, NAVY),
        ("uc3", 810, "UC3: Thống kê Lãi gộp, Thuế 2 Sheet/XML & Thu nợ FIFO (F3)", GREEN_BG, GREEN),
        ("uc4", 1045, "UC4: Quản lý Kho, Quy đổi ĐVT & Nhập Excel 7 cột (F4)", PURPLE_BG, PURPLE),
        ("uc5", 1280, "UC5: Tra cứu, Sửa (-R1 / Lưu đè) & Hủy Hóa đơn cũ (F5)", AMBER_BG, AMBER),
        ("uc6", 1515, "UC6: Sao lưu mã hóa .efbak & Kích hoạt Bản quyền Ed25519", RED_BG, RED),
    ]
    uc_boxes: dict[str, tuple[int, int, int, int]] = {}
    for uid, cy, label, fill, col in use_cases:
        uc_boxes[uid] = _oval(sc, uid, 1500, cy, 560, 82, label, fill, col, F_SM_B)

    # Left actor associations (strictly fan-out, 0 crossings)
    for idx, uid in enumerate(("uc1", "uc2", "uc3", "uc4", "uc5", "uc6")):
        sy = 815 + idx * 32
        box = uc_boxes[uid]
        _arrow(
            sc,
            [(430, sy), (box[0], (box[1] + box[3]) // 2)],
            NAVY,
            4,
            head_end=False,
            src_node="act_owner",
            dst_node=uid,
        )

    # Right actor associations routed in non-intersecting lanes
    _arrow(
        sc,
        [(2695, 380), (2550, 380), (2550, 340), (uc_boxes["uc1"][2], 340)],
        TEAL,
        4,
        head_end=False,
        src_node="act_cust",
        dst_node="uc1",
    )
    _arrow(
        sc,
        [(2695, 455), (2575, 455), (2575, 575), (uc_boxes["uc2"][2], 575)],
        TEAL,
        4,
        head_end=False,
        src_node="act_cust",
        dst_node="uc2",
    )
    _arrow(
        sc,
        [(2695, 530), (2600, 530), (2600, 775), (uc_boxes["uc3"][2], 775)],
        TEAL,
        4,
        head_end=False,
        src_node="act_cust",
        dst_node="uc3",
    )
    _arrow(
        sc,
        [(2695, 925), (2540, 925), (2540, 845), (uc_boxes["uc3"][2], 845)],
        GREEN,
        4,
        head_end=False,
        src_node="act_tax",
        dst_node="uc3",
    )
    _arrow(
        sc,
        [(2695, 1465), (2540, 1465), (2540, 1515), (uc_boxes["uc6"][2], 1515)],
        PURPLE,
        4,
        head_end=False,
        src_node="act_bak",
        dst_node="uc6",
    )

    return _save_scene(sc, "fig03_usecase_overview.png")


# ------------------------------------------------------------------------------
# FIG 04: DFD LEVEL 0 (CONTEXT DIAGRAM - SLIDE CH.2A S30 & S35 EXACT NOTATION)
# ------------------------------------------------------------------------------
def gen_fig04_dfd_level0() -> Path:
    sc = _new_scene(
        "fig04",
        "BIỂU ĐỒ LUỒNG DỮ LIỆU MỨC 0 (DFD KHUNG CẢNH — SLIDE CH.2A S30 & S35)",
        "Hình chữ nhật: Tác nhân ngoài  •  Hình tròn/Oval: Tiến trình 0 duy nhất  •  "
        "Luồng dữ liệu đánh số (1)..(7) kèm giải thích bên dưới",
    )

    # Center Process 0 (True Oval per Slide Ch.2a S30/S35)
    _oval(
        sc,
        "p0",
        1600,
        740,
        245,
        205,
        "0\nHỆ THỐNG\nELECTROFLOW\nPOS v1.0",
        RED_BG,
        RED,
        F_B,
    )

    # 4 External Entities as crisp sharp RECTANGLES (Slide Ch.2a S30)
    _sharp_box(
        sc, "e1", (140, 210, 740, 360), "Chủ cửa hàng", BLUE_BG, NAVY, F_H2, NAVY, border_w=4
    )
    _sharp_box(
        sc,
        "e2",
        (140, 1110, 740, 1260),
        "Khách lẻ / Thợ thầu",
        TEAL_BG,
        TEAL,
        F_H2,
        TEAL,
        border_w=4,
    )
    _sharp_box(
        sc,
        "e3",
        (2460, 210, 3060, 360),
        "Cơ quan Thuế & Office",
        GREEN_BG,
        GREEN,
        F_H2,
        GREEN,
        border_w=4,
    )
    _sharp_box(
        sc,
        "e4",
        (2460, 1110, 3060, 1260),
        "Kho Sao lưu & License",
        PURPLE_BG,
        PURPLE,
        F_H2,
        PURPLE,
        border_w=4,
    )

    # Numbered flows (1)..(7) routed cleanly without crossings (matching Slide S35!)
    _arrow(sc, [(740, 265), (1490, 265), (1490, 560)], NAVY, 4, src_node="e1", dst_node="p0")
    _pill(sc, 1135, 265, "(1) Lệnh bán, nhập kho, sửa/hủy HĐ", BLUE_BG, NAVY, NAVY)

    _arrow(sc, [(1370, 680), (440, 680), (440, 360)], NAVY, 4, src_node="p0", dst_node="e1")
    _pill(sc, 900, 680, "(2) Tồn thấp, lãi gộp [Ctrl+H], trạng thái", BLUE_BG, DARK, NAVY)

    _arrow(sc, [(440, 1110), (440, 815), (1370, 815)], TEAL, 4, src_node="e2", dst_node="p0")
    _pill(sc, 900, 815, "(3) Yêu cầu mua hàng & tiền trả nợ FIFO", TEAL_BG, TEAL, TEAL)

    _arrow(sc, [(1490, 920), (1490, 1185), (740, 1185)], TEAL, 4, src_node="p0", dst_node="e2")
    _pill(sc, 1135, 1185, "(4) Phiếu bán hàng, VietQR, đối chiếu nợ", TEAL_BG, DARK, TEAL)

    _arrow(sc, [(1710, 560), (1710, 285), (2460, 285)], GREEN, 4, src_node="p0", dst_node="e3")
    _pill(sc, 2090, 285, "(5) Phiếu .docx/.xlsx + Bảng kê 2 Sheet/XML", GREEN_BG, GREEN, GREEN)

    _arrow(sc, [(1830, 740), (2760, 740), (2760, 1110)], PURPLE, 4, src_node="p0", dst_node="e4")
    _pill(sc, 2300, 740, "(6) Tệp .efbak (AES-256-GCM)", PURPLE_BG, PURPLE, PURPLE)

    _arrow(sc, [(2460, 1185), (1710, 1185), (1710, 920)], RED, 4, src_node="e4", dst_node="p0")
    _pill(sc, 2090, 1185, "(7) Dữ liệu khôi phục & license.key Ed25519", RED_BG, RED, RED)

    # Numbered Flow Dictionary + 4-symbol Notation Legend (Slide S30 & S35)
    _card(
        sc,
        "legend_nums",
        (140, 1320, 3060, 1595),
        "MÔ TẢ CÁC LUỒNG DỮ LIỆU MỨC KHUNG CẢNH (1)–(7) — CHUẨN SLIDE CHƯƠNG 2A (S35)",
        "• (1) Đầu vào từ Chủ quầy: thông tin đơn hàng POS, phiếu nhập kho BQ gia quyền, "
        "Import Excel 7 cột, lệnh sửa (-R1 / Lưu đè) / hủy HĐ.\n"
        "• (2) Phản hồi về Chủ quầy: danh sách hàng sắp hết tồn (<= min), bảng lãi gộp "
        "chụp giá vốn [Ctrl+H], thông báo lỗi ErrorCode / trạng thái Read-Only.\n"
        "• (3) & (4) Giao tiếp Khách/Thợ: giỏ hàng, thanh toán tiền mặt/chuyển khoản, "
        "trả nợ FIFO <-> Phiếu bán hàng nội bộ, VietQR & bảng đối chiếu công nợ.\n"
        "• (5), (6) & (7) Ra Thuế/Lưu trữ: xuất Word/Excel công thức động, Excel thuế "
        "12 cột / XML UTF-8; xuất/nhập .efbak mã hóa và nạp khóa bản quyền Ed25519.",
        NAVY,
        CARD_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    _card(
        sc,
        "legend_sym",
        (140, 1625, 3060, 1720),
        "CHÚ GIẢI 4 KÝ HIỆU CHUẨN DFD (SLIDE CHƯƠNG 2A — S30)",
        "Hình chữ nhật sắc cạnh: Tác nhân ngoài (External Entity)   •   "
        "Hình Oval: Chức năng / Tiến trình (Process 0)   •   "
        "Hai vạch song song (ở Mức 1): Kho dữ liệu   •   Mũi tên: Luồng dữ liệu",
        DARK,
        SLATE_BG,
        body_align="center",
        hdr_h=34,
        body_font=F_XS,
    )

    return _save_scene(sc, "fig04_dfd_level0_context.png")


# ------------------------------------------------------------------------------
# FIG 05: DFD LEVEL 1 (TOP-LEVEL DECOMPOSITION - BALANCED, ZERO CROSSINGS)
# ------------------------------------------------------------------------------
def generate_all_figures() -> list[Path]:
    """Build all 14 ET3260 diagrams, check zero collisions, and sync into LaTeX image folders."""
    from scripts._fig_part2 import (
        gen_fig05_dfd_level1,
        gen_fig06_activity_pos,
        gen_fig07_activity_revision_fifo,
        gen_fig08_state_transitions,
        gen_fig09_erd_3nf,
    )
    from scripts._fig_part3 import (
        gen_fig10_norm_xml,
        gen_fig11_architecture,
        gen_fig12_structured_design,
        gen_fig13_security,
        gen_fig14_testing_git,
    )

    builders = [
        gen_fig01_incremental_4p,
        gen_fig02_bpc,
        gen_fig03_usecase,
        gen_fig04_dfd_level0,
        gen_fig05_dfd_level1,
        gen_fig06_activity_pos,
        gen_fig07_activity_revision_fifo,
        gen_fig08_state_transitions,
        gen_fig09_erd_3nf,
        gen_fig10_norm_xml,
        gen_fig11_architecture,
        gen_fig12_structured_design,
        gen_fig13_security,
        gen_fig14_testing_git,
    ]
    paths = [fn() for fn in builders]
    for dst_dir in (REPORT_IMG_DIR, SLIDES_IMG_DIR):
        dst_dir.mkdir(parents=True, exist_ok=True)
        for p in paths:
            shutil.copy2(p, dst_dir / p.name)
    return paths


if __name__ == "__main__":
    generated = generate_all_figures()
    print(f"GENERATED_{len(generated)}_ET3260_FIGURES_ZERO_CROSSINGS:")
    for item in generated:
        print(f"  {item}")
