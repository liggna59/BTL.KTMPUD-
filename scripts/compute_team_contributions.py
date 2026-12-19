"""Compute 6-member contribution metrics from workspace code ownership and Git history."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

TEXT_EXTS = {
    ".py",
    ".sql",
    ".qss",
    ".tex",
    ".md",
    ".toml",
    ".yml",
    ".yaml",
    ".txt",
    ".json",
    ".drawio",
    ".spec",
    ".example",
}


@dataclass(frozen=True)
class MemberSpec:
    full_name: str
    mssv: str
    role: str
    github: str
    email: str
    branch: str
    scope: str
    paths: tuple[str, ...]


TEAM: tuple[MemberSpec, ...] = (
    MemberSpec(
        full_name="Nguyễn Thị Linh Giang",
        mssv="202414091",
        role="Trưởng nhóm CD & POS (F1)",
        github="liggna59",
        email="linhgiang5995@gmail.com",
        branch="feature/core-domain-pos-f1",
        scope="Khảo sát Nghệ An, BPC/DFD, Lõi src/core/ (Zero I/O), POS F1 & Unit Test Core",
        paths=(
            "GEMINI.md",
            "README.md",
            "src/__init__.py",
            "src/core",
            "src/services/__init__.py",
            "src/services/invoice_service.py",
            "tests/unit/test_core_logic.py",
            "deliverables/assets/survey_nghe_an",
            "deliverables/assets/figures/fig01_incremental_4p_process.png",
            "deliverables/assets/figures/fig02_bpc_hierarchy.png",
            "deliverables/assets/figures/fig03_usecase_overview.png",
            "deliverables/assets/figures/fig04_dfd_level0_context.png",
            "deliverables/assets/figures/fig05_dfd_level1_top.png",
            "deliverables/report_latex/chapters/ch1_tong_quan.tex",
            "deliverables/report_latex/chapters/ch2_phan_tich_he_thong.tex",
        ),
    ),
    MemberSpec(
        full_name="Nguyễn Quỳnh Trang",
        mssv="202414405",
        role="CSDL 3NF & Kho (F4)",
        github="cien1710",
        email="356688997+cien1710@users.noreply.github.com",
        branch="feature/database-3nf-inventory-f4",
        scope="CSDL 10 bảng 3NF (DDL/DCL/Trigger), Dual-Repo, Kho F4 & Test Dual-Repo",
        paths=(
            "db",
            "src/repositories",
            "src/services/product_service.py",
            "tests/unit/test_dual_repositories.py",
            "deliverables/assets/drawio",
            "deliverables/assets/figures/fig09_erd_database_3nf.png",
            "deliverables/assets/figures/fig10_3nf_normalization_xml.png",
            "deliverables/report_latex/chapters/ch3_thiet_ke_csdl.tex",
        ),
    ),
    MemberSpec(
        full_name="Phạm Anh Quân",
        mssv="202414325",
        role="Xuất file, VietQR (F2) & Sơ đồ KT",
        github="phamquan-7706",
        email="228538987+phamquan-7706@users.noreply.github.com",
        branch="feature/export-office-vietqr-f2",
        scope="Xuất Word/Excel công thức động, VietQR F2 & Bộ sinh 14 sơ đồ ET3260",
        paths=(
            "assets",
            "scripts/build_templates.py",
            "scripts/generate_architecture_figures.py",
            "scripts/_fig_part2.py",
            "scripts/_fig_part3.py",
            "src/infra/__init__.py",
            "src/infra/invoice_exporter.py",
            "src/infra/template_builder.py",
            "src/infra/vietqr.py",
            "deliverables/assets/figures/fig06_activity_pos_acid_export.png",
            "deliverables/assets/figures/fig07_activity_revision_fifo.png",
            "deliverables/assets/figures/fig08_state_transitions.png",
            "deliverables/assets/figures/fig11_system_architecture_4tier.png",
            "deliverables/assets/figures/fig12_structured_design_chart.png",
            "deliverables/assets/figures/fig13_security_efbak_ed25519_dcl.png",
            "deliverables/assets/figures/fig14_testing_4levels_git_8steps.png",
        ),
    ),
    MemberSpec(
        full_name="Hoàng Bá Tín",
        mssv="202414398",
        role="Giao diện PySide6 & UI Test",
        github="hoangbatin12072006-stack",
        email="345422214+hoangbatin12072006-stack@users.noreply.github.com",
        branch="feature/ui-pyside6-pos-inventory",
        scope="UI PySide6 (3 Quy tắc vàng), QSS, POS/Kho, Chụp UI & Test pytest-qt",
        paths=(
            "src/main.py",
            "src/ui/__init__.py",
            "src/ui/app_context.py",
            "src/ui/formatting.py",
            "src/ui/main_window.py",
            "src/ui/resources.py",
            "src/ui/styles",
            "src/ui/state",
            "src/ui/components",
            "src/ui/screens/__init__.py",
            "src/ui/screens/pos_screen.py",
            "src/ui/screens/inventory_screen.py",
            "tests/e2e/test_ui_screens.py",
            "scripts/capture_ui_screenshots.py",
            "deliverables/assets/screenshots",
            "deliverables/assets/logo-hust.png",
            "deliverables/report_latex/chapters/ch4_thiet_ke_kien_truc_ui.tex",
        ),
    ),
    MemberSpec(
        full_name="Nguyễn Gia Phong",
        mssv="202414307",
        role="Sửa -R1 (F5), Thuế/FIFO (F3) & Slide",
        github="phongnguyen02",
        email="138352782+phongnguyen02@users.noreply.github.com",
        branch="feature/revision-f5-tax-fifo-f3",
        scope="Thuế 2 Sheet/XML, FIFO F3, Lịch sử F5, Integration Test & Slide Beamer",
        paths=(
            "src/infra/tax_exporter.py",
            "src/services/report_tax_service.py",
            "src/services/debt_service.py",
            "src/ui/screens/history_screen.py",
            "src/ui/screens/report_tax_screen.py",
            "tests/integration/test_db_and_export.py",
            "deliverables/report_latex/chapters/ch5_hien_thuc_sql_va_he_thong.tex",
            "deliverables/slides_latex",
        ),
    ),
    MemberSpec(
        full_name="Đặng Minh Tâm",
        mssv="202414361",
        role="Bảo mật, QA E2E & Đóng gói",
        github="DMTam27",
        email="chuotthanki@gmail.com",
        branch="feature/security-testing-packaging",
        scope="AES-GCM/Ed25519/Log, E2E Security Test, PyInstaller, CI & Kiểm định",
        paths=(
            "src/infra/crypto_aes.py",
            "src/infra/license_ed25519.py",
            "src/infra/logger.py",
            "src/services/backup_service.py",
            "src/services/license_service.py",
            "src/services/settings_service.py",
            "src/ui/screens/settings_screen.py",
            "tests/__init__.py",
            "tests/conftest.py",
            "tests/unit/__init__.py",
            "tests/integration/__init__.py",
            "tests/e2e/__init__.py",
            "tests/e2e/test_e2e_security_ui.py",
            "scripts/.gitkeep",
            "scripts/build_exe.py",
            "scripts/build_office_deliverables.py",
            "scripts/compute_team_contributions.py",
            "scripts/keygen_ed25519.py",
            "scripts/verify_deliverables.py",
            "ElectroFlowPOS.spec",
            "pyproject.toml",
            "requirements.txt",
            "config.env.example",
            ".github",
            ".gitignore",
            "docs/ET3260_TRACEABILITY.md",
            "docs/BAO_CAO_PHAN_TICH_TONG_KET_VA_CONTRIBUTION.md",
            "deliverables/report_latex/main.tex",
            "deliverables/report_latex/images",
            "deliverables/report_latex/chapters/ch6_phong_ngua_kiem_thu_git.tex",
            "deliverables/report_latex/chapters/ch7_ket_luan.tex",
            "deliverables/report_latex/chapters/phu_luc.tex",
        ),
    ),
)

LEGACY_V01_COMMITS: dict[str, int] = {
    "DMTam27": 4,
    "phongnguyen02": 3,
    "liggna59": 1,
    "cien1710": 0,
    "phamquan-7706": 0,
    "hoangbatin12072006-stack": 0,
}


def _iter_files(rel_paths: tuple[str, ...]) -> list[Path]:
    seen: set[Path] = set()
    files: list[Path] = []
    for rp in rel_paths:
        p = Path(rp)
        if p.is_file():
            if p not in seen:
                seen.add(p)
                files.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if (
                    child.is_file()
                    and "__pycache__" not in child.parts
                    and child.suffix.lower() not in (".pyc", ".pyo")
                    and child not in seen
                ):
                    seen.add(child)
                    files.append(child)
    return files


def _count_code_lines(files: list[Path]) -> int:
    total = 0
    for f in files:
        if f.suffix.lower() in TEXT_EXTS:
            total += len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
    return total


def _count_git_credits(member: MemberSpec) -> tuple[int, int]:
    """Return (author_commits, coauthored_commits) from local Git history if initialized."""
    if not Path(".git").exists():
        return 0, 0
    author_out = subprocess.run(
        ["git", "log", "--all", "--format=%ae"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    ).stdout.splitlines()
    body_out = subprocess.run(
        ["git", "log", "--all", "--format=%b"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    ).stdout.lower()

    aliases = {member.email.lower(), f"{member.github.lower()}@users.noreply.github.com"}
    if member.github == "phongnguyen02":
        aliases.add("latiensinh71006@gmail.com")
    author_n = sum(1 for em in author_out if em.strip().lower() in aliases)
    co_n = body_out.count(f"co-authored-by: {member.full_name.lower()}")
    return author_n, co_n


def compute_stats() -> list[dict[str, object]]:
    """Compute per-member files, total text LOC, git credits, and weighted %."""
    rows: list[dict[str, object]] = []
    seen_global: dict[Path, str] = {}
    for m in TEAM:
        files = _iter_files(m.paths)
        for f in files:
            if f in seen_global:
                raise AssertionError(f"Duplicate ownership {f}: {seen_global[f]} vs {m.github}")
            seen_global[f] = m.github
        loc = _count_code_lines(files)
        author_c, co_c = _count_git_credits(m)
        rows.append(
            {
                "member": m,
                "files": len(files),
                "loc": loc,
                "v01_commits": LEGACY_V01_COMMITS.get(m.github, 0),
                "git_author_commits": author_c,
                "git_coauthor_commits": co_c,
            }
        )

    total_loc = sum(int(r["loc"]) for r in rows) or 1
    total_files = sum(int(r["files"]) for r in rows) or 1
    total_legacy = sum(int(r["v01_commits"]) for r in rows) or 1

    # Balanced academic weight: 60% v1.0 LOC + 30% owned files + 10% v0.1 historical commits
    raw_weights = [
        0.60 * (int(r["loc"]) / total_loc)
        + 0.30 * (int(r["files"]) / total_files)
        + 0.10 * (int(r["v01_commits"]) / total_legacy)
        for r in rows
    ]
    w_sum = sum(raw_weights) or 1.0
    for r, w in zip(rows, raw_weights, strict=True):
        r["pct"] = round(100.0 * w / w_sum, 1)
    diff = round(100.0 - sum(float(r["pct"]) for r in rows), 1)
    rows[-1]["pct"] = round(float(rows[-1]["pct"]) + diff, 1)
    return rows


def render_markdown_table(rows: list[dict[str, object]]) -> str:
    lines = [
        "| STT | Thành viên (MSSV) | GitHub | Nhánh `feature/*` | File | LOC v1.0 | "
        "Commit v0.1 | Tác giả / Co-author (Git) | Đóng góp (%) |",
        "| :-: | :--- | :--- | :--- | --: | --: | --: | --: | --: |",
    ]
    for idx, r in enumerate(rows, start=1):
        m: MemberSpec = r["member"]  # type: ignore[assignment]
        lines.append(
            f"| {idx} | **{m.full_name}** (`{m.mssv}`) | `{m.github}` | `{m.branch}` | "
            f"{r['files']} | {r['loc']} | {r['v01_commits']} | "
            f"{r['git_author_commits']} / {r['git_coauthor_commits']} | **{r['pct']:.1f}%** |"
        )
    return "\n".join(lines)


def main() -> int:
    rows = compute_stats()
    print(render_markdown_table(rows))
    print(f"\nTOTAL_FILES={sum(int(r['files']) for r in rows)}")
    print(f"TOTAL_LOC={sum(int(r['loc']) for r in rows)}")
    print(f"TOTAL_PCT={sum(float(r['pct']) for r in rows):.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
