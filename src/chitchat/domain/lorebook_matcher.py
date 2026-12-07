# src/chitchat/domain/lorebook_matcher.py
# [v1.0.0] 로어북 키워드 매칭 엔진
#
# spec.md §12.4 알고리즘을 구현한다:
# 1. 최근 N개 메시지에서 텍스트를 결합한다.
# 2. 각 LoreEntry의 activation_keys를 casefold하여 'in' 연산자로 매칭한다.
# 3. priority 내림차순 → title 오름차순으로 정렬한다.
# 4. 최대 max_entries개 (기본 12) 선택, 총 토큰 합이 max_tokens (기본 3000)을 초과하면 중단.
from __future__ import annotations
import logging
from chitchat.domain.prompt_blocks import PromptBlock, estimate_tokens
from chitchat.domain.profiles import LoreEntryData

logger = logging.getLogger(__name__)

# spec.md §12.4 기본값
_DEFAULT_MAX_ENTRIES = 12
_DEFAULT_MAX_TOKENS = 3000
_DEFAULT_SCAN_MESSAGES = 8


def match_lore_entries(
    entries: list[LoreEntryData],
    recent_messages: list[str],
    max_entries: int = _DEFAULT_MAX_ENTRIES,
    max_tokens: int = _DEFAULT_MAX_TOKENS,
    scan_messages: int = _DEFAULT_SCAN_MESSAGES,
    extra_scan_texts: list[str] | None = None,
) -> list[PromptBlock]:
    """최근 메시지 및 추가 컨텍스트(current_input, SceneState)에서 로어북 키워드를 매칭한다.

    FD-05 (HIGH-05):
    - max_tokens 초과 시 break가 아닌 continue로 하위 작은 엔트리도 수용한다.
    - extra_scan_texts로 current_input과 SceneState 텍스트를 윈도우 손실 없이 함께 스캔한다.
    - 매칭된 블록 본문에 entry.title을 포함한다.
    """
    # 1. 검색 텍스트 생성: 마지막 scan_messages개 + extra_scan_texts 결합 후 casefold
    scan_texts = list(recent_messages[-scan_messages:]) if scan_messages > 0 else []
    if extra_scan_texts:
        scan_texts.extend(text for text in extra_scan_texts if text)
    search_text = " ".join(scan_texts).casefold()

    if not search_text.strip():
        return []

    # 2. 활성 엔트리 중 키워드 매칭
    matched: list[LoreEntryData] = []
    for entry in entries:
        if not entry.enabled:
            continue
        # activation_keys 중 하나라도 검색 텍스트에 포함되면 매칭
        for raw_key in entry.activation_keys:
            key = raw_key.strip().casefold()
            if key and key in search_text:
                matched.append(entry)
                break

    # 3. priority 내림차순 → title 오름차순 정렬
    matched.sort(key=lambda e: (-e.priority, e.title.casefold()))

    # 4. max_entries, max_tokens 제한 적용 (초과 항목은 continue로 건너뜀)
    result: list[PromptBlock] = []
    total_tokens = 0
    for entry in matched:
        if len(result) >= max_entries:
            break
        block_text = f"[{entry.title}] {entry.content}"
        tokens = estimate_tokens(block_text)
        if total_tokens + tokens > max_tokens:
            continue
        result.append(PromptBlock.create(
            kind="lorebook",
            content=block_text,
            source_id=entry.id,
        ))
        total_tokens += tokens

    logger.debug("로어북 매칭: %d/%d 엔트리, %d 토큰", len(result), len(matched), total_tokens)
    return result
