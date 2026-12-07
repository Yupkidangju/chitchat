# ChitChat 동적 월드 리메디에이션 & 채팅 중심 B&W UI 리팩토링 코더 Handoff 프롬프트

아래 프롬프트를 코더 에이전트에게 그대로 복사해 전달하면, 감사 근거([dynamic_world_audit_report.md](dynamic_world_audit_report.md))와 동결된 리메디에이션 계획([dynamic_world_remediation_plan.md](dynamic_world_remediation_plan.md))을 기준으로 Phase 0~4 전체를 순차 구현·검증합니다.

---

## 1. Master Full-Scope Handoff Prompt (전체 일괄 완수용 — 권장)

```text
당신은 ChitChat 프로젝트의 리메디에이션 및 UI 리팩토링 전담 코더입니다.
이전 스웜 감사에서 현재 ChitChat이 데이터 손실(CRIT-01), 한국어 동적 세계관 동결(CRIT-02), UI 설정 데드락(CRIT-06) 등으로 인해 실제 멀티턴 동적 월드 RP가 불가능한 상태임이 확인되었습니다.
아래 기준 문서를 먼저 읽고, 동결된 결정(FD-01 ~ FD-13)과 Phase 0 → Phase 4 로드맵을 순서대로 끝까지 구현·검증하십시오.

[필독 기준 문서]
1. AGENTS.md, AI_CODING_STANDARD.md, AI_IMPLEMENTATION_DOC_STANDARD.md
2. docs/remediation/dynamic_world_audit_report.md (확정 결함 CRIT-01~08, HIGH-01~12, MED-01~06, LOW, Verified Healthy)
3. docs/remediation/dynamic_world_remediation_plan.md (동결된 결정 FD-01~FD-13, Phase 0~4 구현 순서 및 완료 게이트)
4. spec.md, DESIGN_DECISIONS.md, designs.md, implementation_summary.md

[필수 작업 원칙 — Document-First & Phase Gate]
1. 각 Phase를 시작하기 전 관련 계약 변경을 spec.md / DESIGN_DECISIONS.md / designs.md에 먼저(또는 동일 작업 단위로) 반영하십시오.
2. 각 Phase마다 실패를 재현하는 RED 회귀 테스트를 먼저 작성한 뒤 구현하여 GREEN으로 만드십시오.
3. Phase N의 Gate(`.venv/bin/pytest -q`, `.venv/bin/ruff check .`, `.venv/bin/mypy src/chitchat` 및 해당 Phase 필수 E2E/마이그레이션 검증)를 모두 통과한 뒤 다음 Phase로 넘어가십시오.
4. 특히 다음 4가지는 절대 누락하지 마십시오:
   - CRIT-01 회귀 테스트는 반드시 **비어 있지 않은 Mock Provider 스트림 + prompt_snapshot != None**으로 1턴 저장 → 2턴 히스토리 재주입 → PostTurnAnalyzer assistant_text 전달까지 검증할 것.
   - CRIT-02/HIGH-01~05는 한국어 자연 RP 35턴+ 시나리오에서 SceneState 추가→갱신→해소→FIFO 퇴거 및 선언문 오탐 0건("안으로 들어간다", "안녕하세요", "정면", "피아니스트" 통과)을 테스트로 증명할 것.
   - Phase 2 Alembic 마이그레이션은 ORM create_all()이 아니라 실제 `alembic upgrade head`(신규 DB + `a1c6a13881f4` 구버전 업그레이드)로 `ON DELETE CASCADE` 및 `PRAGMA foreign_key_check`를 검증할 것.
   - Phase 4 UI 리팩토링(FD-13):
     (a) 채팅 중심 3-존 워크스페이스(좌측 슬림 세션 레일 + 중앙 채팅 스테이지 + 우측 정보 패널)로 재구성하고, 앱 진입 즉시 채팅 화면이 열리게 할 것.
     (b) 9개 관리/설정 화면(공급자, 모델, 페르소나, 사용자 역할, 로어북, 월드북, 채팅 프로필, 프롬프트 순서, 일반 설정)은 채팅을 끊지 않고 **클릭으로 열리는 별도 오버레이 설정/관리 패널**로 통합할 것(설정 패널을 열고 닫아도 활성 세션과 WebSocket 연결이 유지되어야 함).
     (c) 전체 UI를 **미니멀리즘 블랙 & 화이트(Monochrome Editorial B&W)** 라이트(기본)/다크 이중 테마로 리팩토링하고, UI 크롬의 이모지 남발·2px 컬러 보더·네이비/핫핑크 팔레트를 제거하며 누락 CSS 변수 6종과 `--font-size-base`를 완비할 것.
     (d) Phase 0~2에서 복구한 편집/삭제 버튼, 세션 전환 가드, UserPersona reset 수정, 되감기/재생성/수동 상태 편집 UI가 Phase 4 리팩토링 후에도 100% 동작할 것.

[절대 금지 사항]
- 기존 sealed 감사 문서(`docs/multi_audit/1`~`8`)와 이전 턴 기록(`docs/remediation/turn2`~`turn8`)을 수정하지 마십시오.
- 실행하지 않은 테스트/브라우저 검증을 통과했다고 보고하지 마십시오.
- 사용자 명시 요청 없이 `git commit`, `git push`, `git tag`를 실행하지 마십시오.

[최종 산출물 및 보고]
- Phase 0~4 완료 후 `implementation_summary.md`, `CHANGELOG.md`, `docs/remediation/dynamic_world_remediation_evidence.md`에 변경 파일, Phase별 실행 명령 및 실제 출력 수치, 실DB/실브라우저(라이트/다크)/빌드(`python scripts/build.py`) 검증 결과, 잔여 리스크를 기록하고 보고하십시오.
```

---

## 2. Phase별 분할 Handoff 프롬프트 (단계별 검수 진행용)

### Phase 0: 즉시 치명 결함 차단 (`CRIT-01, 03, 04, 05, 06, 08`)
```text
docs/remediation/dynamic_world_audit_report.md와 dynamic_world_remediation_plan.md의 Phase 0(FD-01, FD-02 취소부, FD-03 스키마/4청크, FD-07 편집/삭제·세션/reset 가드)만 구현하십시오.
1) chat_service.py:271 content 변수 섀도잉 제거 + 비어 있지 않은 Mock Provider 다중 턴 E2E 회귀 테스트 추가.
2) chat.py:_stream_ai_response() 취소/예외 시 producer_task.cancel() + await 추가.
3) LoreEntry 읽기/쓰기 단일 제약 통일 및 PromptService enabled=True 격리; WorldBatchSaveRequest 40개 상향 + 부분 선택 UI.
4) providers.js / models.js / chat_profiles.js 편집 버튼, chat_session.js 삭제 버튼 연결, user_personas.js reset 시 #up-id 초기화, selectSession/connectWebSocket/상태조회에 generation + AbortSignal 가드 추가.
완료 후 pytest/ruff/mypy 전수 통과와 변경 증거를 보고하십시오. (Git 커밋 금지)
```

### Phase 1: 한국어 동적 세계관 & 컨텍스트 & 실시간 채팅 정상화 (`CRIT-02, 07, HIGH-01, 02일부, 04~06, 10~12, MED-04`)
```text
dynamic_world_remediation_plan.md의 Phase 1(FD-02 analyzing/keepalive, FD-03 category, FD-04, FD-05, FD-06, FD-07 UX부)을 구현하십시오.
spec.md/DESIGN_DECISIONS.md 계약을 먼저 동기화한 뒤:
1) PostTurnAnalyzer: 해소/요약 verbatim 제거, established_facts 자동 승격 크래시 제거, 영어 11단어 플래그 제한 제거, 한국어 선언문 정규식 오탐 수정, 부분 실패 격리, SceneState 시간순 유지 및 32/64 FIFO 퇴거, 분석 프롬프트/파서 보강.
2) PromptAssembler/PromptService: dynamic_state 독립 필수 블록 분리, 한국어 가중치 estimate_tokens() + 400 초과 1회 축소 재시도, PromptOrder 상대 배치 및 역할 교대 정규화, present_character_ids 이름 매핑, AIPersona 정적/동적 충돌 및 2중 JSON 중복 제거, lorebook_matcher continue 수정 + SceneState 스캔 + 월드북 전역 정렬/5000토큰 상한.
3) app.py 글로벌 ValueError/LookupError/IntegrityError → 422/404/409 매핑, WorldEntry.category 전 계층 연결, WS analyzing 이벤트/30s ping keepalive/Enter 차단/Inspector 강제 탭 전환 제거 및 미표시 필드 렌더링.
한국어 35턴+ RP 테스트 포함 pytest/ruff/mypy PASS 후 보고하십시오.
```

### Phase 2: 실DB 무결성 & 스냅샷 기반 되감기/재생성/수동 상태 개입 (`HIGH-07~09, 11, MED-03, 05`)
```text
dynamic_world_remediation_plan.md의 Phase 2(FD-08, FD-09, FD-10)를 구현하십시오.
1) 신규 Alembic 마이그레이션으로 chat_messages.session_id 및 turn_results.*_message_id ON DELETE CASCADE 반영 + 누락 FK 인덱스 추가, migrations.py WAL checkpoint/사이드카 정리, chitchat.sqlite3 head 동기화.
2) delete_ai_persona() dynamic_states 검사, 비활성 페르소나 동적 상태 제외, 기동 시 streaming 고착 복구, _session_tasks 락 안전화, Lorebook/Worldbook PUT 추가, created_at 보존, 중복 북 ID 차단, ModelCache 비파괴 업서트.
3) 턴별 pre-turn 스냅샷 저장 및 rewind / regenerate / retry-analysis / scene-state·dynamic-state 수동 편집·reset / 세션 중도 프로필 전환 API+UI 구현.
alembic upgrade head 실DB 검증 및 pytest/ruff/mypy PASS 후 보고하십시오.
```

### Phase 3: VibeSmith 심리 루프 & 연관 기억 검색 & 어댑터 마감 (`HIGH-02일부, 03, MED-01, 02, LOW`)
```text
dynamic_world_remediation_plan.md의 Phase 3(FD-11, FD-12)을 구현하십시오.
1) PostTurnAnalyzer에 전체 캐릭터 id↔name 매핑과 캐릭터별 VibeSmith 심리 정책 주입.
2) topic_comfort 델타 및 active_defense_strategy 갱신 경로 구현.
3) 쓰기 전용 memories 테이블을 실제 연관 기억 검색 저장소로 승격(아카이브 유지 + 키워드/emotional_impact/최신성 상위 기억 프롬프트 주입), 64메시지+ 롤링 요약, 관계 수치 체감·감정 기본선 회귀, turn_number 수정, TurnResult 연속성 블록 주입.
4) capability_mapper null 방어 & Gemini supports_json_mode 추출, OpenRouter/LM Studio usage 청크 처리, Dead 설정/레거시 정리.
장기 턴 및 심리 루프 테스트 포함 pytest/ruff/mypy PASS 후 보고하십시오.
```

### Phase 4: 채팅 중심 UI + 클릭 오픈 설정 패널 + 미니멀리즘 B&W 테마 & 통합 인수 검증 (`FD-13, MED-06`)
```text
dynamic_world_remediation_plan.md의 Phase 4(FD-13, MED-06)를 구현하고 designs.md/spec.md/implementation_summary.md를 최종 동기화하십시오.
1) index.html / layout.css / components.css / app.js / chat.js를 채팅 중심 3-존 워크스페이스(좌측 슬림 세션 레일 + 중앙 채팅 스테이지 + 우측 정보 패널)로 리팩토링.
2) 기존 9개 관리/설정 뷰(공급자, 모델, 페르소나, 사용자 역할, 로어북, 월드북, 채팅 프로필, 프롬프트 순서, 일반 설정)를 활성 세션·WS를 끊지 않고 클릭(및 Ctrl+,)으로 여는 별도 오버레이 설정 패널(#settings-panel, role="dialog", 포커스 트랩/Esc 복원)로 이전.
3) variables.css를 순수 미니멀리즘 블랙&화이트(Monochrome Light 기본 + Monochrome Dark, 1px 헤어라인 보더, UI 크롬 이모지 제거, 누락 변수 6종 및 --font-size-base 연결)로 교체.
4) personas.js JSON 양방향 동기화/수동 생성, prompt_order.js 토글/초기화/BLOCK_COLORS 오타 수정 적용 및 Phase 0~2 모든 UI 기능(편집/삭제/되감기/재생성/수동 상태 수정) 무손실 확인.
5) scripts/verify_spa_*.mjs 갱신 후 라이트/다크 실브라우저 E2E, pytest/ruff/mypy, python scripts/build.py 실행 및 docs/remediation/dynamic_world_remediation_evidence.md 작성 후 보고하십시오.
```
