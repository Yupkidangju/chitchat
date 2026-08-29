# Sub Audit Report — Coverage Supplement 1

## 1. Audit Metadata

- Audit Turn: `2`
- Supplement: `1`
- Perspective: `A02 — API/runtime/architecture/data integrity`
- User Goal: Provider async iterator가 정상 종료했지만 meaningful text delta가 없을 때 ChatService가 빈 assistant를 성공으로 처리하는지 검증
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `AI_AUDIT_DOC_STANDARD.md`
- Contract Path: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Original Report: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/sub_audit_02_api_runtime.md` (읽거나 수정하지 않음)
- Audit date: `2026-08-29` (Asia/Seoul)

## 2. Assigned Scope

- `ChatService` provider iterator completion, assistant persistence, state transition and callbacks
- OpenRouter/LM Studio invalid-SSE/zero-content normalization behavior
- WebSocket callback and frontend `chunk`/`done`/`error` consumption semantics
- Existing deterministic test coverage for empty/meaningless streams

## 3. Excluded and Uninspected Scope

- No files under `docs/audit/` or `docs/multi_audit/` were read; the original report was not opened or changed.
- No real provider, network, credential, paid API, browser session, or live WebSocket server was used.
- No source, tests, config, product documents, user DB, or build artifact was modified.
- Provider behavior was exercised only with an in-memory DB and deterministic fake HTTP/adapter objects.

## 4. Evidence Examined

### Implementation

- `src/chitchat/services/chat_service.py:386-445`
- `src/chitchat/services/chat_service.py:176-180`
- `src/chitchat/db/models.py:259-278`
- `src/chitchat/providers/openrouter_provider.py:223-250`
- `src/chitchat/providers/lmstudio_provider.py:206-233`
- `src/chitchat/domain/provider_contracts.py:148-158`
- `src/chitchat/api/routes/chat.py:512-587`
- `frontend/js/pages/chat_composer.js:44-110,118-151`

### Existing tests searched

- `tests/test_session_state_machine.py`
- `tests/test_provider_connection.py`
- `tests/test_model_list.py`
- `tests/test_vibe_fill_service.py`
- `tests/test_multi_audit_remediation.py`

### Deterministic no-network probes

```text
EmptyAdapter.stream_chat() terminates without yielding a chunk:
→ assistant_content_repr ''
→ assistant_count 1
→ chunks []
→ finish_count 1
→ finish_full_text_repr ''
→ errors []
→ status active

ZeroDeltaAdapter yields ChatStreamChunk(delta='', finish_reason='stop'):
→ assistant_content_repr ''
→ assistant_count 1
→ chunks ['']
→ finish_count 1
→ finish_full_text_repr ''
→ errors []
→ status active

OpenRouterProvider with only invalid/non-data/empty-choice lines then [DONE]:
→ chunks 0, deltas []

LMStudioProvider with only invalid/non-data/empty-choice lines then [DONE]:
→ chunks 0, deltas []

Coverage anchor search:
→ no explicit empty/zero-delta/SSE-empty ChatService regression test anchors found
```

The complete local baseline also passed:

```text
PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest -q -p no:cacheprovider
→ 280 passed, 228 warnings in 9.09s
```

## 5. Findings

### [A02-S1-F001] 정상 종료한 무의미 스트림이 빈 assistant 성공 턴으로 저장됨

- Area: Provider stream completion → ChatService → SQLite `chat_messages` → WebSocket callbacks → frontend
- Severity: Major
- Status: Confirmed
- Summary: Provider iterator가 한 번도 meaningful text를 내지 않거나 `delta=""`만 내고 정상 종료해도 ChatService는 이를 provider failure로 분류하지 않는다. 빈 문자열 assistant row를 저장하고 `on_finish`를 호출하며 세션을 `active`로 복구한다. invalid SSE lines가 adapter에서 모두 skip되어 0 chunk가 된 OpenRouter/LM Studio도 동일한 경로를 탄다.
- Evidence:
  - `src/chitchat/services/chat_service.py:388-405`에서 `full_text`는 `""`로 시작하고, iterator가 종료되면 content 존재/공백 여부를 검사하지 않은 채 `:407-409`의 `save_assistant_message(..., full_text, ...)`로 전달된다.
  - `src/chitchat/services/chat_service.py:426-431`은 post-turn 후 세션을 `active`로 전이하고 항상 `on_finish(full_text, ..., saved_msg.id, ...)`를 호출한다. no-provider-analyzer 경로에서는 `turn_result_status="no_change"`가 되어 done 성공 의미가 유지된다.
  - `src/chitchat/db/models.py:259-278`의 `ChatMessageRow.content`는 `nullable=False`일 뿐 `min_length`/non-empty CHECK가 없다. `save_assistant_message`(`chat_service.py:176-180`)도 빈 content를 거부하지 않는다.
  - `src/chitchat/providers/openrouter_provider.py:223-250`과 `lmstudio_provider.py:206-233`은 `data:`가 아닌 line, JSON parse failure, 빈 `choices`를 각각 `continue`한다. `[DONE]`에 도달하면 예외 없이 0 chunk 정상 종료가 된다.
  - `ChatStreamChunk.delta` 자체도 `provider_contracts.py:148-158`에서 빈 문자열을 허용하고, ChatService는 빈 delta를 `on_chunk`로 그대로 전달한다.
  - 실제 in-memory DB probe에서 empty iterator와 zero-delta iterator 모두 assistant 1행(`content == ''`), finish callback 1회(full text `''`), error callback 0회, 최종 session status `active`를 기록했다.
- Expected Basis: 사용자의 명시적 coverage 질문, shared audit contract의 `producer → validation → storage/transport → consumer → observable effect → failure/recovery` 요구, `ChatCompletionMessage.content`의 최소 1자 계약(`provider_contracts.py:129-133`) 및 의미 있는 provider response만 success/done으로 간주해야 한다는 데이터/UX 불변조건. 제품 문서가 빈 assistant 성공을 명시적으로 허용하지 않으므로, 허용 여부는 별도 명세 결정이 필요하다.
- Actual: stream completion 자체가 success 판정이 된다. response text가 비어 있어도 assistant 메시지·prompt snapshot이 저장되고 callback은 done 경로로 간다. Provider protocol error가 모두 skip된 경우에도 오류가 표면화되지 않는다.
- Frontend observable effect:
  - `src/chitchat/api/routes/chat.py:532-570`의 `on_finish`는 done JSON을 예약하고 error를 보내지 않는다.
  - `frontend/js/pages/chat_composer.js:44-59`에서 no-chunk 케이스는 AI streaming bubble을 만들지 않는다. 이어서 `:60-93`의 done handler는 `streamingMsg`가 없어도 state refresh와 `_restoreSendButton()`를 실행한다.
  - zero-delta 케이스는 빈 chunk가 bubble을 만들지만 done에서 즉시 non-streaming으로 바뀌므로 meaningful content가 없다. 새로고침하면 DB의 빈 assistant row가 history bubble로 렌더링된다(`chat_utils.js:17-41`).
- Impact: 서버·DB·client가 “응답 성공”이라는 서로 다른 관찰을 만들지만 실제 AI content는 없다. 사용자는 오류나 재시도 안내 없이 입력은 소비된 것으로 보며, 다음 턴 history에는 빈 assistant가 포함된다. invalid SSE 또는 provider-side content omission이 반복되면 빈 턴이 누적되고 post-turn analyzer가 빈 assistant text를 분석하게 되어 RP continuity/TurnResult 품질도 저하된다.
- Suggested Action: normal chat의 success invariant를 명시하고 `received_meaningful_delta`/`full_text.strip()` 검사를 iterator 종료 직후 수행한다. meaningful text가 없으면 iterator를 닫은 뒤 `ProviderStreamError` 또는 명시적 empty-response failure로 전환하여 assistant row와 done callback을 만들지 않고, session을 `failed`(또는 사용자가 취소한 경우에만 `stopped`)로 남기며 WS error를 보낸다. 빈 delta는 transport에서 버리거나, finish-only metadata와 contentless completion을 별도 typed status로 구분한다. OpenRouter/LM Studio adapters는 malformed-line/empty-choice 수를 추적하고 valid chunk 없이 끝난 stream을 silent success로 반환하지 않도록 공통 normalization helper를 사용한다.
- Re-audit Method: 다음 deterministic matrix를 각각 실행한다: (a) zero chunk + normal end, (b) `delta=""` + finish, (c) whitespace-only delta, (d) invalid SSE only + `[DONE]`, (e) empty choices + `[DONE]`, (f) valid text then empty finish. 각 케이스에서 assistant row/content, session status, callback count/type/order, post-turn invocation, frontend bubble/error/done state를 검사한다. (a-e)는 assistant 미저장·done 미발행·error 발행을 확인하고, (f)는 text 보존·정상 done을 확인한다.
- Confidence: High
- Notes: 실제 provider 호출 없이도 adapter parser와 ChatService end-to-end service→DB→callback 경계를 재현했다. 현재 280개 테스트는 direct non-empty assistant save, connection/list mocks, non-empty fake stream 또는 post-turn JSON을 다루지만 empty/meaningless ChatService stream 회귀를 직접 잠그지 않는다.

## 6. Uncertainties and Clarifications Needed

1. 제품 계약에서 빈 assistant 응답을 정상적인 모델 결과로 허용하는지 명시해야 한다. 허용한다면 `done`/DB/UI 의미와 재시도 UX를 문서화해야 하며, 허용하지 않는다면 F001의 suggested failure path를 계약으로 확정해야 한다.
2. “meaningful”의 판정이 `len(text) > 0`인지 `text.strip()` 후 non-empty인지, tool-call/finish-only provider event를 어떤 typed result로 표현할지 결정이 필요하다.
3. Post-turn analyzer가 활성화된 경우 empty assistant가 먼저 저장된 뒤 analyzer가 호출되는 현재 순서는 확인되었으나, empty-response failure에서 analyzer를 호출하지 않을지 별도 정책을 정해야 한다.

## 7. Perspective Decision

- `A02-S1-F001` is a confirmed Major runtime/data-integrity finding.
- The direct question answer is **Yes**: no-meaningful-delta normal completion currently persists an empty assistant, emits the finish/done success path, and restores `active` rather than surfacing a provider error. With a configured post-turn analyzer, the stream is still treated as completed first; analyzer failure may alter `turn_result_status` to `failed`, but it does not convert the empty stream into a WebSocket stream error.
- Existing local tests passing does not close this gap because the empty completion boundary is absent from the test matrix.
- Supplement decision: `HOLD` for the API/runtime question until empty-response semantics are specified, implemented consistently, and re-audited across adapters, ChatService, DB, WebSocket and frontend.

## 8. Coder Handoff

`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/sub_audit_02_api_runtime_supplement_1.md`를 먼저 읽고, A02-S1-F001을 프로젝트 문서와 실제 코드에 대조하여 정책을 확정한 뒤 수정하세요. 계약 변경이 필요하면 관련 문서를 먼저 갱신하고, 수정 후 empty/zero-delta/invalid-SSE/whitespace/valid-text stream 회귀 테스트와 DB·WebSocket·frontend 증거를 기록하세요. 외부 provider 호출은 별도 승인 없이 수행하지 마세요.
