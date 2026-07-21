import json
import hashlib
from typing import List, Tuple, Dict, Any, Optional

__version__: str = "1.0.1"
__manifest__: str = "CRA_PROTOCOL_v2.1"

__all__ = [
    "floats_to_binary24",
    "binary24_to_floats",
    "floats_to_hex",
    "hex_to_floats",
    "evaluate_quantization_error",
    "build_arweave_manifest_payload",
    "__version__",
    "__manifest__",
]


def floats_to_binary24(floats: List[float]) -> str:
    """
    Quantizes three normalized [0.0, 1.0] floats into a 24-bit big-endian binary string.
    Raises ValueError on invalid component length.
    """
    if len(floats) != 3:
        raise ValueError(f"Expected 3 components, received {len(floats)}")

    packed = 0
    for val in floats:
        clamped = max(0.0, min(1.0, float(val)))
        quantized_byte = int(round(clamped * 255.0))
        packed = (packed << 8) | quantized_byte

    return f"{packed:024b}"


def binary24_to_floats(
    binary_str: str, precision: Optional[int] = 6
) -> Tuple[float, float, float]:
    """
    Reconstructs normalized [0.0, 1.0] floats from a 24-bit big-endian binary string.
    
    :param binary_str: 24-character binary string.
    :param precision: Decimal places to round reconstructed floats. 
                      Set to None for full IEEE-754 precision.
    :return: Tuple of 3 normalized floats.
    """
    if len(binary_str) != 24 or not set(binary_str).issubset({"0", "1"}):
        raise ValueError("Input must be a valid 24-digit binary string.")

    packed = int(binary_str, 2)
    reconstructed = []

    for shift in (16, 8, 0):
        byte_val = (packed >> shift) & 0xFF
        val = byte_val / 255.0
        reconstructed.append(round(val, precision) if precision is not None else val)

    return (reconstructed[0], reconstructed[1], reconstructed[2])


def floats_to_hex(floats: List[float]) -> str:
    """
    Direct conversion from normalized floats to 6-character hex string.
    """
    binary_str = floats_to_binary24(floats)
    packed = int(binary_str, 2)
    return f"{packed:06x}"


def hex_to_floats(
    hex_str: str, precision: Optional[int] = 6
) -> Tuple[float, float, float]:
    """
    Direct conversion from 6-character hex string to normalized floats.
    """
    clean_hex = hex_str.lstrip("#")
    if len(clean_hex) != 6:
        raise ValueError("Hex string must be exactly 6 characters.")

    packed = int(clean_hex, 16)
    binary_str = f"{packed:024b}"
    return binary24_to_floats(binary_str, precision=precision)


def evaluate_quantization_error(
    original: List[float], reconstructed: Tuple[float, float, float]
) -> List[float]:
    """
    Calculates absolute delta error per channel between source and decoded values.
    """
    return [abs(o - r) for o, r in zip(original, reconstructed)]


def build_arweave_manifest_payload(
    test_vectors: List[List[float]]
) -> Dict[str, Any]:
    """
    Constructs a deterministic JSON payload, embedded schema definition, and 
    cryptographic SHA-256 state hash for immutability anchoring on Arweave/AO.
    """
    records = []
    for vec in test_vectors:
        b24 = floats_to_binary24(vec)
        h6 = floats_to_hex(vec)
        decoded = binary24_to_floats(b24, precision=None)
        err = evaluate_quantization_error(vec, decoded)

        records.append({
            "vector": vec,
            "binary24": b24,
            "hex6": h6,
            "reconstructed_ieee754": list(decoded),
            "max_channel_error": max(err),
        })

    payload = {
        "protocol_manifest": __manifest__,
        "module_version": __version__,
        "codec": "ao_fp24_codec",
        "schema": "https://arweave.net/CRA_PROTOCOL_v2.1/schemas/fp24_codec.json",
        "records": records,
    }

    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    state_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    return {
        "payload": payload,
        "serialized_json": serialized,
        "state_sha256": state_hash,
        "tags": [
            {"name": "Content-Type", "value": "application/json"},
            {"name": "App-Name", "value": "CRA_PROTOCOL"},
            {"name": "App-Version", "value": __manifest__},
            {"name": "Module-Version", "value": __version__},
            {"name": "Type", "value": "Codec-Verification-Anchor"},
            {"name": "State-Hash", "value": state_hash},
        ],
    }


if __name__ == "__main__":
    canonical_vectors = [
        ("White Point", [1.0, 1.0, 1.0], "111111111111111111111111", "ffffff", 0.0),
        ("Black Point", [0.0, 0.0, 0.0], "000000000000000000000000", "000000", 0.0),
        ("Mid Gray",    [0.5, 0.5, 0.5], "100000001000000010000000", "808080", 0.001961),
    ]

    print(f"=== AO FP24 CODEC v{__version__} VERIFICATION ===")
    print(f"Manifest Target: {__manifest__}\n")

    for name, vec, expected_b24, expected_hex, max_err_bound in canonical_vectors:
        b24 = floats_to_binary24(vec)
        h6 = floats_to_hex(vec)
        decoded = binary24_to_floats(b24, precision=None)
        err = evaluate_quantization_error(vec, decoded)

        assert b24 == expected_b24, f"Binary mismatch on {name}"
        assert h6 == expected_hex, f"Hex mismatch on {name}"
        assert max(err) <= max_err_bound + 1e-6, f"Error bound exceeded on {name}"

        print(f"[{name}] {vec}")
        print(f"  Binary: {b24} | Hex: #{h6}")
        print(f"  Max Channel Error: {max(err):.6f}\n")

    manifest_data = build_arweave_manifest_payload([v[1] for v in canonical_vectors])
    print(f"Arweave State SHA256: {manifest_data['state_sha256']}")
    print("STATUS: ALL CANONICAL VECTORS VERIFIED (PASS)")