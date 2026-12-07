# ChitChat Round 2 Polish Pass 코더 Handoff 프롬프트

Round 2 전면 감사([dynamic_world_round2_audit_report.md](dynamic_world_round2_audit_report.md)) 결과 **🟡 CONDITIONAL PASS** 판정을 받았습니다.  
Round 1 Critical 8건은 모두 해소되었으며, 최종 Release PASS를 위해 새로 확인된 **High 11건(`R2-H01`~`R2-H11`)**과 **Medium 9건(`R2-M01`~`R2-M09`)**을 마무리하는 **Round 2 Polish Pass Handoff 프롬프트**입니다.

---

## 1. Master Round 2 Polish Pass Handoff Prompt (코더 전달용 — 전체 일괄 마감)

```text
당신은 ChitChat 프로젝트의 Round 2 감사 후속 마감(Polish Pass) 전담 코더입니다.
Round 2 독립 감사 결과 Round 1의 Critical 8건은 모두 해소되어 CONDITIONAL PASS 판정을 받았으나, Final Release PASS를 막는 확정 High 11건(R2-H01~R2-H11)과 Medium 9건(R2-M01~R2-M09)이 확인되었습니다.
아래 감사 보고서를 읽고 Batch A → Batch B → Batch C 순서로 수정·회귀 테스트 추가·검증을 완수하십시오.

[필독 기준 문서]
1. docs/remediation/dynamic_world_round2_audit_report.md (모든 R2-H01~H11, R2-M01~M09 상세 근거 및 수정 방향)
2. docs/remediation/dynamic_world_remediation_plan.md (FD-01~FD-13 원본 계약)
3. AGENTS.md, AI_CODING_STANDARD.md, spec.md, DESIGN_DECISIONS.md, designs.md

[필수 작업 내역 — Batch A → Batch B → Batch C]

■ Batch A: FD-10 × FD-11 데이터 무결성 & 프로필 동기화 (R2-H01, R2-H02, R2-H03, R2-M04, R2-M05)
1. R2-H01 (`chat_service.py:1139-1163`): `reset_session_state()`에서 `scope="dynamic"|"all"`일 때 단일 DB 트랜잭션 안에서 해당 세션 모든 `DynamicStateRow`에 연결된 `MemoryRow`도 함께 `DELETE`하고 과거 비활성 캐릭터 상태도 일관 정리하십시오.
2. R2-H02 (`repositories.py:1056-1126`, `prompt_service.py:242`):
   - `rollback_messages_and_restore_snapshot()`이 `ds_state.turn_count`가 아닌 롤백 기준 세션 턴 번호(`restored_turn_number`)로 `MemoryRow.turn_number > restored_turn_number`를 삭제하게 수정하십시오.
   - `snap_map`에 없는 사후 생성(`switch_session_profile` 등) `DynamicStateRow`/`MemoryRow`도 복원 시 함께 삭제/초기화하십시오.
   - `prompt_service.py:242`의 최신성 점수 `current_turn`도 세션 assistant 턴 수 기준으로 통일하십시오.
3. R2-H03 (`chat_service.py:965-1012`): `retry_turn_analysis()`는 최신 어시스턴트 턴만 허용하고(과거 턴은 되감기 안내 422), `partial` 턴 재분석 전 `pre_dynamic_blobs_json`(+ `memories`) 기준 상태를 선복원해 이중 누적을 차단하십시오.
4. R2-M04: FD-10 REST 요청(`rewind`, `regenerate`, `retry-analysis`, `reset`, 수동 상태 편집, `profile` 전환)이 스트리밍 중일 때 락 대기 대신 즉시 HTTP 409로 거부하고, `assistant` 메시지 대상 `rewind(include_target=True)` 시 고아 `user` 메시지가 남지 않게(또는 명시적 쌍 처리) 정리하십시오.
5. R2-M05: `PUT /api/chat-profiles/{id}`·`PostTurnAnalyzer:406` 사후 추가 캐릭터 초기 관계 투영, `GET /sessions/{id}/dynamic-state` 비활성/제거 캐릭터 필터링, 수동 상태 편집의 SQL CAS·`present_character_ids` 실존 검증·`topic_comfort` 32키 상한·`rolling_digest` PUT(또는 스펙/문서 일치) 및 `ProviderService.delete_provider()` 단일 트랜잭션화를 처리하십시오.

■ Batch B: AI 파이프라인 & 컨텍스트 호환성 (R2-H04, R2-H05, R2-H06, R2-M01, R2-M02, R2-M03, R2-M06)
6. R2-H04 (`post_turn_analyzer.py:248-258, 271-278`): `claim_bridged`에서 `canonical_target`↔`normalized_claim` 키워드/토큰 교집합 검증을 필수로 결합하고, `character_enter/leave`는 실제 대사 원문(`source_span` 또는 원문 발화)에 캐릭터 이름이 존재하는지 필수로 검증하십시오.
7. R2-H05 (`prompt_assembler.py:239-248, 281-288`): `chat_history` 뒤 Post-History 배치 시 중간 `role="system"` 슬롯을 생성하지 말고, `current_input` 사용자 메시지의 구조화 프리픽스(`[장면 참고 맥락]\n...\n\n[현재 입력]\n...`)로 결합해 Gemini/OpenRouter/LM Studio 모두에서 단일 선두 `system` + 엄격한 `user`/`assistant` 교대를 보장하십시오. (`dynamic_state` 배치/스냅샷 순서 일치 + 단일 `assistant` 선행 제거 포함: R2-M06)
8. R2-H06 (`openrouter_provider.py:285-289`, `lmstudio_provider.py:273-277`, `chat_service.py:57-78, 639-650`): `OpenRouterProvider` HTTP 400 시 `ProviderApiError(status_code=400, ...)`를 던지게 수정해 50% 축소 재시도가 실제로 발동하게 하고, `LMStudioProvider` 비-오버플로 400 오재시도 차단 및 히스토리 빈 상태 시 `worldbook`/`lorebook` 축소 폴백을 추가하십시오.
9. R2-M01 / M02 / M03 / M06:
   - `refresh_rolling_digest()`를 초기 앵커(예: 400자) + 최신 유실 구간(800자) 슬라이딩 균형으로 개선하십시오.
   - `PromptService.build_prompt()` 및 `refresh_rolling_digest()`가 `turn_results` 전체 스냅샷 blob을 전수 로드하지 않게 경량 조회(`defer` 또는 전용 쿼리)로 변경하십시오.
   - `PostTurnAnalyzer` 템플릿의 `"active_defense_strategy": ""` 기본값 제거(생략 가능 명시), `no_change` 턴 `regress_emotional_baseline()` 호출, 모델 `supported_parameters`/`max_output_tokens` capability 필터링, `player_commitments` 부분 격리 및 `"앞면"`/`"가면"` 오탐 보완, 부재 부모 북 엔트리 생성 404 정합성을 처리하십시오.

■ Batch C: 프론트엔드 A11y · Dark Mode · 실시간 채팅 UX · E2E & 문서 (R2-H07~R2-H11, R2-M07~R2-M09)
10. R2-H07 (`chat_composer.js:290-312, 404-411`, `chat_service.py:685-690`): `analyzing` 중단/오류 시(`analyzingMsg || (data.committed && data.message_id)`) 완료 AI 응답 텍스트를 덮어쓰지 않고 `statusCode='failed'`로 `재분석` 버튼을 즉시 노출하며, `stopStreaming()`은 `"중지 요청 중..."` 대기 후 서버 확인 시 복원하고, `chat_service.py:688`에 `session.status == "streaming"` 가드를 추가하십시오.
11. R2-H08 (`chat_composer.js`, `chat_session.js`, `chat_utils.js`): 세션 전환/삭제 시 `lastSceneState`/`characterNameById`/`lastDynamicCharacters`를 초기화하고, `done` 시 `renderedMessageIds` 갱신, `재생성` 버튼은 마지막 어시스턴트 버블에만 노출 + 중복 클릭 가드 + WS 실패 시 `#chat-input`에 `res.user_content` 복원.
12. R2-H09 (`api.js:8-11`): `apiError()`가 422 `body.error.details`(`field: message`)를 에러 메시지에 결합해 토스트로 노출하게 수정하십시오.
13. R2-H10 (`dialog.js:66-122`, `app.js:152-161`): `modal.tabIndex = -1` 부여 + `document` 레벨 `keydown` 위임(최상위 `getTopController()`만 `Esc`/`Tab` 처리, 포커스 이탈 시 첫/끝 요소 복귀) + `focusable()`에 `summary, a[href]` 포함; 채팅 `.modal` 열린 상태에서 `Ctrl+,` 스태킹 역전을 차단하십시오.
14. R2-H11 (`variables.css`, `chat_composer.js:159-169, 467-474, 731-746`): 라이트/다크 `--block-1`..`--block-9` 토큰 정의 및 `#f59e0b`→`var(--warning)` 치환, 데드 컬러 제거.
15. R2-M07 / M08 / M09:
    - `<600px` 헤더·프롬프트 순서 오버플로 수정, `<1024px` 모바일 드로어 `aria-expanded`/포커스/자동닫힘, WCAG AA 대비(Dark `--text-muted`/`.btn-stop`, Light `--success`/`--warning`), `#settings-panel` `tablist` ARIA 및 `showPromptSnapshot()` `aria-selected` 동기화.
    - `#settings-panel` 탭 `signal?.aborted` 전수 적용, `personas.js` `vf-lang` 글로벌 설정 연동 및 JSON 파싱 실패 경고 토스트, `worldbooks.js`/`lorebooks.js` 책 이름 하드코딩 덮어쓰기 제거.
    - `scripts/verify_phase4_chat_first_ui.mjs`에 키보드(`Ctrl+,`/`Esc`/`Tab` 트랩)·반응형(`<1024px`/`<600px`)·동일 WS 소켓/스크롤 유지·실제 편집 `PUT` 검증과 종료 시 픽스처 정리를 추가하고 실행하십시오.
    - 문서 동기화: `spec.md`, `DESIGN_DECISIONS.md`, `designs.md`(`#dynamic-state-panel` 등), `README.md`(5개 언어 최신 기능 반영), `CHANGELOG.md`(중복 헤더 정리), `implementation_summary.md`(독립 PASS 선기재 제거 → 코더 검증 상태로 정정), `docs/remediation/dynamic_world_remediation_evidence.md`(Round 2 마감 패스 실측 증거 추가 및 `rolling_digest` 서술 정정).

[절대 금지 사항]
- 기존 sealed 감사 문서(`docs/multi_audit/1`~`8`)와 이전 턴 기록(`docs/remediation/turn2`~`turn8`) 및 Round 1/2 감사 보고서를 수정하지 마십시오.
- 실행하지 않은 검증을 통과했다고 보고하거나, 독립 재감사 전에 스스로 "독립 PASS"를 선언하지 마십시오.
- 사용자 명시 요청 없이 `git commit`, `git push`, `git tag`를 실행하지 마십시오.

[최종 완료 게이트]
아래 모든 명령을 코드 수정 완료 후 직접 실행하고 실제 출력 결과를 `dynamic_world_remediation_evidence.md`에 기록한 뒤 보고하십시오:
1. `.venv/bin/ruff check .` (0 errors)
2. `.venv/bin/mypy src/chitchat` (0 issues)
3. `.venv/bin/pytest -q` (Batch A/B/C 신규 회귀 테스트 포함 전수 PASS)
4. `node --check` 전체 JS/MJS 통과
5. `/tmp` 격리 실DB `alembic upgrade head` & `PRAGMA foreign_key_check`
6. 4종 SPA 브라우저 스크립트(`verify_spa_lifecycle.mjs`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs`, `verify_phase4_chat_first_ui.mjs`) 실실행 PASS (콘솔 에러 0)
7. `python scripts/build.py` 빌드 검증
```
