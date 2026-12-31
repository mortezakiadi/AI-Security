"""Ed25519-signed checkpoints of the chain head.

A checkpoint says "entry <seq> has hash <hash>" and carries an Ed25519
signature over those two values. Only the holder of the private key can make
one. Anyone with the public key can check one. Checkpoints go in their own
file, which in a real system would be sent somewhere the log writer cannot
change (another account, a write-once bucket, a ticket).
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .chain import canonical


def head_message(seq, hash_hex) -> bytes:
    return canonical({"seq": seq, "hash": hash_hex})


def generate_keys(private_path, public_path):
    """Write a new Ed25519 key pair as PEM files and return (private, public)."""
    key = Ed25519PrivateKey.generate()
    Path(private_path).parent.mkdir(parents=True, exist_ok=True)
    Path(private_path).write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    Path(public_path).write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return key, key.public_key()


def load_private_key(path) -> Ed25519PrivateKey:
    return serialization.load_pem_private_key(Path(path).read_bytes(), password=None)


def load_public_key(path) -> Ed25519PublicKey:
    return serialization.load_pem_public_key(Path(path).read_bytes())


class Signer:
    """Signs chain heads and appends them to the checkpoints file."""

    def __init__(self, private_key: Ed25519PrivateKey, checkpoints_path):
        self.key = private_key
        self.path = Path(checkpoints_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("")

    def sign_head(self, seq, hash_hex) -> dict:
        sig = self.key.sign(head_message(seq, hash_hex))
        cp = {"seq": seq, "hash": hash_hex, "sig": base64.b64encode(sig).decode("ascii")}
        with self.path.open("ab") as f:
            f.write(canonical(cp) + b"\n")
        return cp


def signature_ok(public_key: Ed25519PublicKey, cp: dict) -> bool:
    try:
        public_key.verify(base64.b64decode(cp["sig"]), head_message(cp["seq"], cp["hash"]))
        return True
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False


def read_checkpoints(path) -> list[dict]:
    out = []
    for ln in Path(path).read_text(encoding="utf-8").splitlines():
        if ln.strip():
            out.append(json.loads(ln))
    return out
