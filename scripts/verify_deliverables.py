"""Automated integrity and LaTeX syntax verifier for all ET3260 deliverables."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

from docx import Document
from pptx import Presentation

REPORT_TEX_DIR = Path("deliverables/report_latex")
SLIDES_TEX_DIR = Path("deliverables/slides_latex")
REPORT_ZIP = Path("deliverables/Bao_Cao_BTL_ET3260_ElectroFlowPOS_Overleaf.zip")
SLIDES_ZIP = Path("deliverables/Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS_Overleaf.zip")
REPORT_DOCX = Path("deliverables/Bao_Cao_BTL_ET3260_ElectroFlowPOS.docx")
SLIDES_PPTX = Path("deliverables/Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS.pptx")
FIGURES_DIR = Path("deliverables/assets/figures")
EXPECTED_FIGURES = (
    "fig01_incremental_4p_process.png",
    "fig02_bpc_hierarchy.png",
    "fig03_usecase_overview.png",
    "fig04_dfd_level0_context.png",
    "fig05_dfd_level1_top.png",
    "fig06_activity_pos_acid_export.png",
    "fig07_activity_revision_fifo.png",
    "fig08_state_transitions.png",
    "fig09_erd_database_3nf.png",
    "fig10_3nf_normalization_xml.png",
    "fig11_system_architecture_4tier.png",
    "fig12_structured_design_chart.png",
    "fig13_security_efbak_ed25519_dcl.png",
    "fig14_testing_4levels_git_8steps.png",
)
FIGURE_DIRS = (
    FIGURES_DIR,
    REPORT_TEX_DIR / "images",
    SLIDES_TEX_DIR / "images",
)
EXPECTED_FRAMES = 30
MIN_DOCX_SHAPES = 24

_FRAME_RE = re.compile(r"^\s*\\begin\{frame\}", re.MULTILINE)
_LISTING_RE = re.compile(r"\\begin\{lstlisting\}.*?\\end\{lstlisting\}", re.DOTALL)
_MATH_RES = (
    re.compile(r"\$\$.*?\$\$", re.DOTALL),
    re.compile(r"\\\[.*?\\\]", re.DOTALL),
    re.compile(r"\\\(.*?\\\)", re.DOTALL),
    re.compile(r"(?<!\\)\$.*?(?<!\\)\$", re.DOTALL),
    re.compile(
        r"\\begin\{(equation\*?|align\*?|tikzpicture|axis)\}.*?\\end\{\1\}", re.DOTALL
    ),
)
_AMP_ENV_RE = re.compile(
    r"\\begin\{(tabularx?|longtable|array|align\*?|tikzpicture|axis)\}.*?\\end\{\1\}",
    re.DOTALL,
)
_ARG_CMD_RE = re.compile(
    r"\\(includegraphics|input|label|ref|hyperref|url|graphicspath|usetikzlibrary"
    r"|lstset|pgfplotsset|definecolor)(\[[^\]]*\])?\{[^}]*\}"
)

_DISALLOWED_UNICODE = ("•", "→", "←", "↔", "✓", "≤", "≥", "×")
_BEGIN_RE = re.compile(r"\\begin\{([^}]+)\}")
_END_RE = re.compile(r"\\end\{([^}]+)\}")
_INCLUDE_GFX_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
_INPUT_RE = re.compile(r"\\input\{([^}]+)\}")


def _strip_comments(line: str) -> str:
    """Strip unescaped LaTeX % comments."""
    escaped = False
    for idx, ch in enumerate(line):
        if ch == "\\" and not escaped:
            escaped = True
            continue
        if ch == "%" and not escaped:
            return line[:idx]
        escaped = False
    return line


def _blank(match: re.Match[str]) -> str:
    """Replace matched text with spaces while preserving newlines (line numbers)."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _check_unescaped_specials(tex_path: Path) -> list[str]:
    """Flag bare '&' outside alignment envs and bare '_' outside math/command args."""
    raw_lines = tex_path.read_text(encoding="utf-8").splitlines()
    text = "\n".join(_strip_comments(ln) for ln in raw_lines)
    text = _LISTING_RE.sub(_blank, text)
    text = re.sub(r"\\\\", "  ", text)  # neutralise '\\' line breaks before escape checks
    text = _ARG_CMD_RE.sub(_blank, text)
    for math_re in _MATH_RES:
        text = math_re.sub(_blank, text)
    amp_text = _AMP_ENV_RE.sub(_blank, text)

    errors: list[str] = []
    for lineno, line in enumerate(amp_text.splitlines(), start=1):
        if re.search(r"(?<!\\)&", line):
            errors.append(f"{tex_path}:{lineno}: unescaped '&' outside tabular/math")
    for lineno, line in enumerate(text.splitlines(), start=1):
        if re.search(r"(?<!\\)_", line):
            errors.append(f"{tex_path}:{lineno}: unescaped '_' outside math mode")
    return errors


def _check_latex_project(root_dir: Path, entry_tex: Path, zip_path: Path) -> list[str]:
    errors: list[str] = []
    if not entry_tex.is_file():
        return [f"Missing entry TeX file: {entry_tex}"]
    if not zip_path.is_file():
        return [f"Missing Overleaf archive: {zip_path}"]

    with zipfile.ZipFile(zip_path) as zf:
        zip_names = set(zf.namelist())

    tex_files = sorted(root_dir.rglob("*.tex"))
    for tex_path in tex_files:
        rel_tex = tex_path.relative_to(root_dir).as_posix()
        if rel_tex not in zip_names:
            errors.append(f"{zip_path.name} missing {rel_tex}")

        lines = tex_path.read_text(encoding="utf-8").splitlines()
        env_stack: list[str] = []
        in_listing = False
        brace_balance = 0

        for lineno, raw_line in enumerate(lines, start=1):
            clean = _strip_comments(raw_line)
            if "\\begin{lstlisting}" in clean:
                in_listing = True
                env_stack.append("lstlisting")
                continue
            if "\\end{lstlisting}" in clean:
                if not env_stack or env_stack[-1] != "lstlisting":
                    errors.append(f"{tex_path}:{lineno}: unmatched \\end{{lstlisting}}")
                else:
                    env_stack.pop()
                in_listing = False
                continue
            if in_listing:
                continue

            for bad_ch in _DISALLOWED_UNICODE:
                if bad_ch in clean:
                    errors.append(
                        f"{tex_path}:{lineno}: non-pdfLaTeX Unicode symbol {bad_ch!r}"
                    )

            for m in _BEGIN_RE.finditer(clean):
                env_stack.append(m.group(1))
            for m in _END_RE.finditer(clean):
                end_env = m.group(1)
                if not env_stack or env_stack[-1] != end_env:
                    top = env_stack[-1] if env_stack else "<empty>"
                    errors.append(
                        f"{tex_path}:{lineno}: environment mismatch \\end{{{end_env}}} "
                        f"(expected {top})"
                    )
                else:
                    env_stack.pop()

            # Check balanced braces outside escaped \{ \}
            i = 0
            while i < len(clean):
                if clean[i] == "\\":
                    i += 2
                    continue
                if clean[i] == "{":
                    brace_balance += 1
                elif clean[i] == "}":
                    brace_balance -= 1
                    if brace_balance < 0:
                        errors.append(f"{tex_path}:{lineno}: negative brace balance")
                        brace_balance = 0
                i += 1

            # Verify \includegraphics targets exist on disk and in Overleaf zip
            for gfx in _INCLUDE_GFX_RE.findall(clean):
                candidates = [
                    root_dir / gfx,
                    root_dir / "images" / gfx,
                    root_dir / "figures" / gfx,
                ]
                found = [c for c in candidates if c.is_file()]
                if not found:
                    errors.append(f"{tex_path}:{lineno}: missing image {gfx!r}")
                else:
                    rel_img = found[0].relative_to(root_dir).as_posix()
                    if rel_img not in zip_names:
                        errors.append(f"{zip_path.name} missing image {rel_img}")

            # Verify \input targets exist
            for inc in _INPUT_RE.findall(clean):
                inc_file = root_dir / (inc if inc.endswith(".tex") else f"{inc}.tex")
                if not inc_file.is_file():
                    errors.append(f"{tex_path}:{lineno}: missing \\input target {inc!r}")

        if env_stack:
            errors.append(f"{tex_path}: unclosed environments {env_stack}")
        if brace_balance != 0:
            errors.append(f"{tex_path}: unbalanced braces delta={brace_balance}")
        errors.extend(_check_unescaped_specials(tex_path))

    return errors


def _check_figures() -> list[str]:
    """All 14 figures must exist in every figure folder and no stale fig*.png may remain."""
    errors: list[str] = []
    expected = set(EXPECTED_FIGURES)
    for fig_dir in FIGURE_DIRS:
        for fig_name in EXPECTED_FIGURES:
            if not (fig_dir / fig_name).is_file():
                errors.append(f"Missing engineering figure: {fig_dir / fig_name}")
        for stale in sorted(fig_dir.glob("fig*.png")):
            if stale.name not in expected:
                errors.append(f"Stale figure left behind: {stale}")
    return errors


def verify_all() -> list[str]:
    """Audit Overleaf LaTeX projects, zips, Word report, and PowerPoint slides."""
    errors: list[str] = []
    errors.extend(
        _check_latex_project(REPORT_TEX_DIR, REPORT_TEX_DIR / "main.tex", REPORT_ZIP)
    )
    errors.extend(
        _check_latex_project(
            SLIDES_TEX_DIR,
            SLIDES_TEX_DIR / "slide_trinh_bay_ET3260.tex",
            SLIDES_ZIP,
        )
    )

    errors.extend(_check_figures())

    slides_tex = SLIDES_TEX_DIR / "slide_trinh_bay_ET3260.tex"
    if slides_tex.is_file():
        n_frames = len(_FRAME_RE.findall(slides_tex.read_text(encoding="utf-8")))
        if n_frames != EXPECTED_FRAMES:
            errors.append(f"Expected {EXPECTED_FRAMES} Beamer frames, got {n_frames}")

    if not REPORT_DOCX.is_file():
        errors.append(f"Missing Word report: {REPORT_DOCX}")
    else:
        doc = Document(str(REPORT_DOCX))
        if len(doc.paragraphs) < 20 or len(doc.tables) < 4:
            errors.append(f"Word report too small: {REPORT_DOCX}")
        if len(doc.inline_shapes) < MIN_DOCX_SHAPES:
            errors.append(
                f"Expected >= {MIN_DOCX_SHAPES} embedded figures/screenshots in {REPORT_DOCX}, "
                f"got {len(doc.inline_shapes)}"
            )

    if not SLIDES_PPTX.is_file():
        errors.append(f"Missing PowerPoint deck: {SLIDES_PPTX}")
    else:
        prs = Presentation(str(SLIDES_PPTX))
        if len(prs.slides) != EXPECTED_FRAMES:
            errors.append(
                f"Expected {EXPECTED_FRAMES} slides in {SLIDES_PPTX}, got {len(prs.slides)}"
            )

    return errors


def main() -> int:
    errs = verify_all()
    if errs:
        for err in errs:
            print(f"AUDIT_ERROR: {err}")
        return 1
    print("DELIVERABLES_VERIFIED_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
