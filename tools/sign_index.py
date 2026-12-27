#!/usr/bin/env python3
"""Sign the registry index, and check a signature.

    python tools/sign_index.py sign --index FILE --key PRIVATE.pem --output FILE.sig
    python tools/sign_index.py verify --index FILE --signature FILE.sig --public-key PUBLIC.pem
    python tools/sign_index.py key-id --public-key PUBLIC.pem

The signature file is JSON. Its `signature` is the Ed25519 signature of the exact
bytes of the index, in base64. `keyId` is the SHA-256 of the 32-byte public key,
which is how a reader finds the key among those it trusts. `sha256` and `sequence`
repeat what the index says of itself; they are not what is trusted, the signature
is. The same index and key always give the same file.

The signing itself is done by the `openssl` program, so this tool needs nothing
beyond Python and OpenSSL 3. The private key is never read by this tool: its path
is handed to `openssl`.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SCHEMA = "hydrocouple.registry-signature/1"
# The fixed bytes that precede the 32-byte key in the DER form of an Ed25519 public key.
SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


class SigningError(Exception):
    """Signing or checking could not be done; the message says why."""


def openssl(*arguments: str) -> bytes:
    try:
        done = subprocess.run(["openssl", *arguments], capture_output=True, check=False)
    except FileNotFoundError:
        raise SigningError("the openssl program was not found") from None
    if done.returncode != 0:
        raise SigningError("openssl " + arguments[0] + " failed: " + done.stderr.decode(errors="replace").strip())
    return done.stdout


def raw_public_key(der: bytes) -> bytes:
    if len(der) != len(SPKI_PREFIX) + 32 or not der.startswith(SPKI_PREFIX):
        raise SigningError("the key is not an Ed25519 key")
    return der[len(SPKI_PREFIX):]


def public_key_of_private(key: Path) -> bytes:
    """The 32 public bytes that belong to a private key file."""
    return raw_public_key(openssl("pkey", "-in", str(key), "-pubout", "-outform", "DER"))


def public_key_of_file(public_key: Path) -> bytes:
    """The 32 bytes of a public key file."""
    return raw_public_key(openssl("pkey", "-pubin", "-in", str(public_key), "-pubout", "-outform", "DER"))


def key_id(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sign(index_file: Path, key: Path) -> bytes:
    """The bytes of the signature file for an index file, signed with a private key file."""
    index = index_file.read_bytes()
    try:
        sequence = json.loads(index)["sequence"]
    except (ValueError, KeyError, TypeError):
        raise SigningError("the index is not an index: it has no sequence") from None
    # openssl signs Ed25519 in one pass and so takes the index as a file, not as a stream.
    signature = openssl("pkeyutl", "-sign", "-inkey", str(key), "-rawin", "-in", str(index_file))
    if len(signature) != 64:
        raise SigningError("the key is not an Ed25519 key")
    document = {
        "schema": SCHEMA,
        "algorithm": "ed25519",
        "keyId": key_id(public_key_of_private(key)),
        "sequence": sequence,
        "sha256": hashlib.sha256(index).hexdigest(),
        "signature": base64.b64encode(signature).decode(),
    }
    return (json.dumps(document, indent=2) + "\n").encode()


def problems(index_file: Path, signature_file: bytes, public_key: Path, work: Path) -> list[str]:
    """Why a signature file does not hold for an index file under a public key; empty if it holds.

    `work` is a folder for the one scratch file `openssl` needs.
    """
    index = index_file.read_bytes()
    try:
        document = json.loads(signature_file)
    except ValueError:
        return ["the signature file is not JSON"]
    if not isinstance(document, dict):
        return ["the signature file is not an object"]
    found = []
    if document.get("schema") != SCHEMA:
        found.append(f"schema is not {SCHEMA}")
    if document.get("algorithm") != "ed25519":
        found.append("algorithm is not ed25519")
    if document.get("keyId") != key_id(public_key_of_file(public_key)):
        found.append("keyId is not this public key's")
    if document.get("sha256") != hashlib.sha256(index).hexdigest():
        found.append("sha256 is not this index's")
    try:
        if document.get("sequence") != json.loads(index).get("sequence"):
            found.append("sequence is not this index's")
    except (ValueError, AttributeError):
        found.append("the index is not JSON")
    try:
        signature = base64.b64decode(document.get("signature", ""), validate=True)
    except (ValueError, TypeError):
        signature = b""
    if len(signature) != 64:
        found.append("signature is not 64 bytes in base64")
        return found
    work.mkdir(parents=True, exist_ok=True)
    scratch = work / "signature.bin"
    scratch.write_bytes(signature)
    try:
        openssl("pkeyutl", "-verify", "-pubin", "-inkey", str(public_key), "-rawin",
                "-in", str(index_file), "-sigfile", str(scratch))
    except SigningError:
        found.append("the signature does not hold for this index and key")
    finally:
        scratch.unlink(missing_ok=True)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    signing = commands.add_parser("sign")
    signing.add_argument("--index", type=Path, required=True)
    signing.add_argument("--key", type=Path, required=True)
    signing.add_argument("--output", type=Path, required=True)
    checking = commands.add_parser("verify")
    checking.add_argument("--index", type=Path, required=True)
    checking.add_argument("--signature", type=Path, required=True)
    checking.add_argument("--public-key", type=Path, required=True)
    naming = commands.add_parser("key-id")
    naming.add_argument("--public-key", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        if arguments.command == "sign":
            arguments.output.write_bytes(sign(arguments.index, arguments.key))
            print(f"signed {arguments.index} into {arguments.output}")
        elif arguments.command == "verify":
            found = problems(arguments.index, arguments.signature.read_bytes(),
                             arguments.public_key, arguments.signature.parent)
            for problem in found:
                print(problem, file=sys.stderr)
            if found:
                return 1
            print(f"{arguments.signature} holds for {arguments.index}")
        else:
            print(key_id(public_key_of_file(arguments.public_key)))
    except (SigningError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
