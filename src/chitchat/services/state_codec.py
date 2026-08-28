"""SceneState blob의 bounded encode/decode 경계."""

from __future__ import annotations

import zstandard as zstd

from chitchat.domain.scene import SceneState

MAX_COMPRESSED_STATE_BYTES = 1 * 1024 * 1024
MAX_DECOMPRESSED_STATE_BYTES = 4 * 1024 * 1024


class SceneStateBlobError(ValueError):
    """SceneState blob이 손상되었거나 size/schema 정책을 위반했다."""


def encode_scene_state(state: SceneState) -> bytes:
    raw = state.model_dump_json().encode("utf-8")
    if len(raw) > MAX_DECOMPRESSED_STATE_BYTES:
        raise SceneStateBlobError("SceneState 해제 크기가 상한을 초과합니다.")
    compressed = zstd.ZstdCompressor(level=3).compress(raw)
    if len(compressed) > MAX_COMPRESSED_STATE_BYTES:
        raise SceneStateBlobError("SceneState 압축 크기가 상한을 초과합니다.")
    return compressed


def decode_scene_state(blob: bytes) -> SceneState:
    if len(blob) > MAX_COMPRESSED_STATE_BYTES:
        raise SceneStateBlobError("SceneState 압축 크기가 상한을 초과합니다.")
    try:
        raw = zstd.ZstdDecompressor().decompress(
            blob, max_output_size=MAX_DECOMPRESSED_STATE_BYTES,
        )
        if len(raw) >= MAX_DECOMPRESSED_STATE_BYTES:
            raise SceneStateBlobError("SceneState 해제 크기가 상한을 초과합니다.")
        return SceneState.model_validate_json(raw)
    except SceneStateBlobError:
        raise
    except Exception as exc:
        raise SceneStateBlobError("SceneState blob이 손상되었거나 지원하지 않는 schema입니다.") from exc
