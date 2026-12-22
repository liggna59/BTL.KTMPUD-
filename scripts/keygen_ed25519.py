"""Internal-only Ed25519 keygen and license signer (NEVER bundle in PyInstaller)."""

from __future__ import annotations

import argparse
import base64
import json
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from src.infra.license_ed25519 import LicensePayload, canonical_payload_bytes


def generate_keypair(out_dir: Path) -> tuple[Path, Path]:
    """Generate a new Ed25519 keypair to ``private.key.hex`` and ``public.key.hex``."""
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_raw = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub_raw = pub.public_bytes(Encoding.Raw, PublicFormat.Raw)

    out_dir.mkdir(parents=True, exist_ok=True)
    priv_path = out_dir / "private.key.hex"
    pub_path = out_dir / "public.key.hex"
    priv_path.write_text(priv_raw.hex(), encoding="utf-8")
    pub_path.write_text(pub_raw.hex(), encoding="utf-8")
    return priv_path, pub_path


def sign_license(
    private_key_bytes: bytes,
    *,
    machine_id: str,
    store_name: str,
    issued_at: str | None = None,
    expires_at: str | None = None,
    edition: str = "PRO_V1",
) -> bytes:
    """Sign a ``LicensePayload`` using raw 32-byte Ed25519 private key."""
    priv = Ed25519PrivateKey.from_private_bytes(private_key_bytes)
    payload = LicensePayload(
        machine_id=machine_id.strip().upper(),
        store_name=store_name.strip(),
        issued_at=issued_at or date.today().isoformat(),
        expires_at=expires_at,
        edition=edition,
    )
    signature = priv.sign(canonical_payload_bytes(payload))
    envelope = {
        "payload": payload.model_dump(mode="json"),
        "signature": base64.b64encode(signature).decode("ascii"),
    }
    return json.dumps(envelope, ensure_ascii=False, indent=2).encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Internal Ed25519 License Keygen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    gen_p = sub.add_parser("gen", help="Generate Ed25519 keypair")
    gen_p.add_argument("--out-dir", type=Path, required=True)

    sign_p = sub.add_parser("sign", help="Sign a license.key file")
    sign_p.add_argument("--priv-hex", type=Path, required=True)
    sign_p.add_argument("--machine-id", required=True)
    sign_p.add_argument("--store-name", required=True)
    sign_p.add_argument("--expires-at", default=None)
    sign_p.add_argument("--edition", default="PRO_V1")
    sign_p.add_argument("--out", type=Path, required=True)

    args = parser.parse_args()
    if args.cmd == "gen":
        priv_p, pub_p = generate_keypair(args.out_dir)
        print(f"Generated private={priv_p} public={pub_p}")
    elif args.cmd == "sign":
        priv_bytes = bytes.fromhex(args.priv_hex.read_text(encoding="utf-8").strip())
        signed = sign_license(
            priv_bytes,
            machine_id=args.machine_id,
            store_name=args.store_name,
            expires_at=args.expires_at,
            edition=args.edition,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(signed)
        print(f"Signed license written to {args.out}")


if __name__ == "__main__":
    main()
