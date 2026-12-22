"""Windows standalone PyInstaller packaging script excluding internal keygen tools."""

from __future__ import annotations

import argparse
import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.build_templates import build_and_verify_templates

APP_NAME = "QuanLyBanHang"
ENTRY_SCRIPT = Path("src/main.py")

REQUIRED_DATA_DIRS: tuple[tuple[str, str], ...] = (
    ("assets/templates", "assets/templates"),
    ("src/ui/styles", "src/ui/styles"),
    ("db/migrations", "db/migrations"),
    ("db/seeds", "db/seeds"),
)

FORBIDDEN_MODULES: tuple[str, ...] = (
    "scripts",
    "scripts.keygen_ed25519",
)

EXCLUDED_QT_BLOAT: tuple[str, ...] = (
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.QtPdf",
    "PySide6.QtMultimedia",
)

REQUIRED_BUNDLE_FILES: tuple[str, ...] = (
    "assets/templates/invoice_template.docx",
    "assets/templates/invoice_template.xlsx",
    "assets/templates/debt_statement_template.docx",
    "src/ui/styles/theme.qss",
    "db/migrations/sqlite/001_init_schema.sql",
    "db/migrations/sqlserver/001_init_schema.sql",
    "db/migrations/sqlserver/002_dcl_roles.sql",
    "db/seeds/001_sample_electrical_goods.sql",
)


def verify_no_keygen_import(src_dir: Path = Path("src")) -> None:
    """AST-audit every file in ``src/`` to ensure scripts/keygen_ed25519 is never imported."""
    if not src_dir.exists():
        raise RuntimeError(f"Source directory not found: {src_dir}")
    for py_file in sorted(src_dir.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("scripts") or "keygen_ed25519" in alias.name:
                        raise RuntimeError(
                            f"Forbidden import {alias.name!r} found in {py_file}"
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod.startswith("scripts") or "keygen_ed25519" in mod:
                    raise RuntimeError(f"Forbidden import from {mod!r} found in {py_file}")
                for alias in node.names:
                    if "keygen_ed25519" in alias.name:
                        raise RuntimeError(
                            f"Forbidden import {alias.name!r} found in {py_file}"
                        )


def build_pyinstaller_args(
    *,
    onefile: bool = False,
    dist_dir: Path = Path("dist"),
    work_dir: Path = Path("build"),
) -> list[str]:
    """Construct reproducible PyInstaller CLI flags with assets and keygen exclusions."""
    args: list[str] = [
        "--noconfirm",
        "--windowed",
        "--clean",
        "--onefile" if onefile else "--onedir",
        "--name",
        APP_NAME,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
    ]
    for src_path, dst_path in REQUIRED_DATA_DIRS:
        args.extend(["--add-data", f"{src_path}{os.pathsep}{dst_path}"])
    for mod in (*FORBIDDEN_MODULES, *EXCLUDED_QT_BLOAT):
        args.extend(["--exclude-module", mod])
    args.extend(["--hidden-import", "lxml._elementpath"])
    args.append(str(ENTRY_SCRIPT))
    return args


def verify_dist_bundle(bundle_dir: Path) -> None:
    """Verify packaged Windows dist folder contains required assets and zero keygen files."""
    if not bundle_dir.exists():
        raise RuntimeError(f"Packaged bundle directory missing: {bundle_dir}")

    exe_path = bundle_dir / f"{APP_NAME}.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"Executable missing from bundle: {exe_path}")

    for item in bundle_dir.rglob("*"):
        if "keygen" in item.name.lower():
            raise RuntimeError(f"Security violation: keygen artifact bundled at {item}")

    for rel in REQUIRED_BUNDLE_FILES:
        direct = bundle_dir / rel
        internal = bundle_dir / "_internal" / rel
        if not direct.is_file() and not internal.is_file():
            raise RuntimeError(f"Required bundled asset missing: {rel} in {bundle_dir}")


def main(argv: list[str] | None = None) -> int:
    """Run template checks, AST audit, tests (optional), PyInstaller build, and verification."""
    parser = argparse.ArgumentParser(description="Package QuanLyBanHang for Windows")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print CLI only")
    parser.add_argument("--onefile", action="store_true", help="Build single-file .exe")
    parser.add_argument("--skip-tests", action="store_true", help="Skip pytest gate before build")
    args = parser.parse_args(argv)

    build_and_verify_templates()
    verify_no_keygen_import()

    if not args.dry_run and not args.skip_tests:
        subprocess.run([sys.executable, "-m", "pytest", "-v", "--tb=short"], check=True)

    pyinstaller_args = build_pyinstaller_args(onefile=args.onefile)
    if args.dry_run:
        print("DRY_RUN_CMD:", " ".join([sys.executable, "-m", "PyInstaller", *pyinstaller_args]))
        print("BUILD_DRY_RUN_OK")
        return 0

    subprocess.run([sys.executable, "-m", "PyInstaller", *pyinstaller_args], check=True)
    if not args.onefile:
        bundle_dir = Path("dist") / APP_NAME
        root_license = Path("license.key")
        if root_license.is_file():
            shutil.copy2(root_license, bundle_dir / "license.key")
        verify_dist_bundle(bundle_dir)
    else:
        exe_file = Path("dist") / f"{APP_NAME}.exe"
        if not exe_file.is_file():
            raise RuntimeError(f"Expected onefile executable not found: {exe_file}")
    print("BUILD_EXE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
