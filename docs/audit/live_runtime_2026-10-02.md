# 실제 앱 기능 및 50턴 이상 상호작용 검증

- 작성일: 2026-10-02, Asia/Seoul
- 상태: 브라우저 연결 부재는 해결됐다. 사용자 우선 요청에 따라 UI 점검·수정을 수행했으며 장기 RP 및 전체 PASS는 미완료다.
- 기준: 현재 `spec.md` §12, §19.2~19.3, `designs.md`, `README.md`, 실제 API/SPA 구현.
- 참고 표준: `AI_IMPLEMENTATION_DOC_STANDARD.md`, `AI_AUDIT_DOC_STANDARD.md`.
- 이전 감사: Turn 8의 FIN-F001~FIN-F020 PASS는 과거 범위의 증거이며 이번 체험을 대체하지 않는다.

## 목표와 실행 경계

구현된 모든 기능을 실제 실행한 앱에서 조작한다. 인물, 사용자, 로어, 세계, 프로필, 프롬프트, 장면 및 동적 상태의 연결을 검증하고 최소 51개 성공 턴 이후에도 초기 설정과 후속 사건의 맥락을 유지하는지 확인한다. 테스트 스크립트나 자동 반복, 과거 테스트 결과만으로 통과 처리하지 않는다.

앱 데이터는 프로젝트 내부 `.codex/live-runtime-20261002/`에 분리한다. 기존 사용자 DB와 비밀정보를 복사하지 않는다. 포트 8000에는 별도 Godot AI 서비스가 실행 중이므로 해당 서비스를 건드리지 않고 8011을 사용한다. 유료 API 및 사용 불가능한 외부 AI 대신 사용자가 허용한 로컬 더미 또는 Codex가 실제 수신 프롬프트를 읽고 응답·분석하는 방식으로 진행한다. 응답이 사전 정답만 재생한다면 모델의 맥락 추론 능력을 검증했다고 주장하지 않는다.

## 실행 순서와 완료 기준

| 단계 | 기능과 확인 사항 | 필요한 실제 증거 | 현재 상태 |
|---|---|---|---|
| 1 | 최초 실행, 데이터 분리, 마이그레이션, health, SPA 제공 | 실행 프로세스와 HTTP 결과 | 서버 확인 완료, 화면 실행 미확인 |
| 2 | Provider 생성/수정/연결/모델 조회, 모델 프로필/파라미터 | UI 조작 결과와 실제 요청·응답 | 대기 |
| 3 | 사용자·AI 페르소나 수동 생성/수정, Vibe 생성/미승인 취소/승인 | UI와 저장 데이터, 다음 프롬프트의 정책·초기 관계 | 대기 |
| 4 | 로어와 세계관 수동 생성/수정, Vibe 초안/승인, 카테고리 | UI, 발동/비발동 프롬프트, 저장 데이터 | 대기 |
| 5 | 대화 프로필 연결과 프롬프트 순서 저장/재조회 | Inspector와 Provider가 실제 수신한 프롬프트 | 대기 |
| 6 | 최소 51개 성공 턴, 두 인물 attribution, 세계 규칙과 로어, 장면 이동·등장·퇴장 | 각 턴 입력/응답/분석, 장면·동적 상태 변화 | 대기 |
| 7 | 초기 비밀·약속 유지, 새 사건·fact·hook 생성과 해결·제거, 오래된 history trimming | 1/10/25/50/51턴의 실제 다음 요청과 기억 탐침 응답 | 대기 |
| 8 | 스트리밍·Stop·오류 후 복구·전환·새로고침·과거 메시지·Inspector | UI와 저장 결과의 일치, 중복/오류 유무 | 대기 |
| 9 | 언어·테마·폰트·출력 언어·설정 저장/초기화 | 실제 화면과 재조회 | 대기 |
| 10 | 생성한 테스트 구성요소와 세션의 삭제, 연관 데이터 소멸 | UI와 삭제 이후 graph 조회 | 대기 |

초기 설정은 폐쇄된 섬의 기록관과 기계공 두 인물, 봉인된 청동 상자, 암호 `푸른 제비 714`, 공유된 세계 규칙과 해결 가능한 의뢰를 사용한다. 대화는 조사→장소 이동→인물 퇴장/재등장→의뢰 해결→후일담으로 진행한다. 51턴 이후 초반 암호, 인물별 관계, 현재 장소, 해결된 의뢰의 부재, 새 의뢰의 존재를 실제 요청에서 확인한다. 세션 재접속 뒤 동일 상태가 유지되어야 한다.

암호는 canonical persona/lore에도 있으므로 암호 재현만으로 장기 기억을 통과시키지 않는다. 초반 실제 대화에서만 새 표식과 약속을 정하고, 초기 대화가 최근 64개 메시지 범위 밖으로 밀린 후에도 continuity/memory에 보존되어 실제 요청에 전달되는지 확인한다. 이후 턴 입력에서 답을 재제공하지 않는 탐침을 사용한다.

기능별 성공, 실패, 미실행을 기록한다. 브라우저 부재나 더미 한계는 앱 결함과 구분한다. 생성·삭제는 이 실행에서 만든 데이터에 한정한다. 전체 표의 실제 증거가 갖춰지고 해결되지 않은 동작 문제가 없어야 완료로 판정한다.

## 현재 환경 증거

- 시작 시 Git 작업 트리는 깨끗했다.
- `cua.getState()`는 `apps: []`, `browsers: []`를 반환했다.
- Chrome 및 내장 브라우저 생성은 각각 `Browser is not available: chrome`, `Browser is not available: iab`로 실패했다. 브라우저 연결 요청을 전달했으며 UI 완료를 주장하지 않는다.
- 포트 8000의 PID 12277은 `godot_ai --transport streamable-http --port 8000 --ws-port 9500`다. chitchat 실행 프로세스가 아니다.
- 기존 `~/.chitchat/chitchat.db`가 존재한다. 앱의 legacy 복사 경로를 피하기 위해 분리 경로에 빈 DB를 먼저 생성한 후 앱의 정규 마이그레이션으로 초기화한다.

## 실행 체크포인트 — 2026-10-02 13:55 KST

- chitchat PID 14375, exec session 71017: `uvicorn chitchat.api.app:create_app --factory --host 127.0.0.1 --port 8011`. 로그: `.codex/live-runtime-20261002/server.log`.
- 시작 로그 `Application startup complete.` 확인. `/api/health` HTTP 200: `status=ok`, `version=1.1.3`; `/` HEAD HTTP 200, HTML 2,801 bytes. 브라우저에서 렌더링한 증거는 아직 없다.
- `/api/providers`와 `/api/sessions` 최초 응답은 빈 배열. `/api/settings.app_data_dir`는 분리한 프로젝트 내부 경로다.
- 로컬 요청 전달 서버 PID 14523, exec session 42594: `.codex/live-runtime-20261002/mailbox_provider.py`, loopback 8012. `/v1/models` HTTP 200.
- 위 서버는 자동 정답 생성이나 턴 반복을 하지 않는다. 요청을 `mailbox/<id>.request.json`에 기록하고 Codex가 작성하는 `<id>.reply.json`의 `content`를 SSE로 전달한다. 분석 응답은 앱의 30초 deadline 안에 작성해야 한다. 전달 스트림·취소·timeout 동작은 아직 실측하지 않았다.
- 실제 앱 REST로 테스트 Provider `prov_01m3xfe8qbgbh0b1te5qm04axr` 생성 HTTP 201, `has_api_key=false`. 연결 테스트 HTTP 200 `ok=true`. 모델 가져오기 및 cache 재조회에서 `codex-manual-rp`, context 8192, output 2048 확인. 이는 백엔드 준비 확인이며 Provider 화면 검증 완료를 뜻하지 않는다.
- 성공 RP 턴 수: **0**. Vibe 생성/승인, 전체 기능 UI, 생성·소멸, 51턴 및 맥락 유지 gate는 미실행이다.
- Git 변경은 이 기록 문서 1개다. 앱 제품 소스는 변경하지 않았다. 로컬 연결 보조 파일과 runtime DB/log는 `.codex/`의 기존 ignore 범위다. `git diff --check` 성공.

다음 작업은 브라우저 연결 재확인 → 8011 실제 화면 열기 → 전체 기능 표 순서대로 조작 → 실제 수신 프롬프트별 Codex 수동 응답 → 51턴 이후 맥락 탐침이다. 기존 서버를 재시작하기 전에 PID/exec handle과 health를 재확인한다.

## 후속 체크포인트 — 2026-10-02 13:58 KST

이 단계는 실제 실행 앱에 단건 REST 요청을 직접 보내 수행했다. 자동 턴 반복이나 테스트 runner를 실행하지 않았다. UI 체험 gate는 미완료다.

- 브라우저 재조회는 여전히 `apps=[]`, `browsers=[]`. 두 서버 PID와 chitchat health는 정상이다. 이전 턴은 서버와 기록을 생성한 진전이며 이번 턴도 실제 생성 결과를 얻은 진전이다.
- Vibe job `d230eb91481e4deb91b37864dfe38ba1`에서 앱이 작성한 한국어 생성 프롬프트를 실제 수신했다. Codex가 요청의 바이브와 schema를 읽고 10개 섹션을 작성해 전달했다. `delivered` 및 `closed` 표식과 앱 초안 응답을 확인했다.
- Vibe 초안의 `id=null`, 이름 서윤/32세/기록관 확인. 생성 직후 `/api/personas`는 여전히 `[]`여서 승인 전 영속화되지 않았음을 확인했다. 초안 반환 데이터로 승인 POST 후 HTTP 201. 전체 응답은 `seo-yun-draft-response.json`, `seo-yun-saved.json`에 보존했다.
- 저장한 서윤 ID `ai_01m3xfh7sb81ey2rrpt9pxxh61`: 신뢰37/친밀도21. 수동 작성한 도현 ID `ai_01m3xfk10eqq3mssqnwrm4f7rz`: 신뢰55/친밀도18. 도현은 Vibe 생성 검증으로 계산하지 않는다.
- 모델 프로필 `mp_01m3xfhqw9qbtnh24vcre8q4cb`, 사용자 하린 `up_01m3xfhqvv651hkbpgwtakh4t5`, 로어북 `lb_01m3xfhqvnqprg2x86gcz1vqyj`, 월드북 `wb_01m3xfhqvb8rtemegs9pgrkp6a` 생성 HTTP 201.
- 로어 엔트리 `le_01m3xfke6rt5rn023b5ykwjhmz`, 세계 엔트리 `we_01m3xfke754zmzqzn5kev7rd4v` 수동 생성 HTTP 201. 수동 World의 category는 빈 문자열이며 World Vibe 카테고리 검증은 별도 미실행이다.
- 대화 프로필 `cp_01m3xfke9bdpxzw2m1nbv6yrkf`가 두 AI 인물·모델·로어·월드를 연결한다. 빈 order 입력은 7개 default object로 정규화됐다.
- 세션 `cs_01m3xfknwx84jhnmc469pm6bxh` 생성 HTTP 201. 장면 revision1이 영속화됐고 두 인물의 DynamicState version1/turn0과 각각의 초기 관계값이 맞다.
- 실제 `/prompt-preview`에서 서윤·도현의 정책과 동적 관계, 세계 규칙, 하린의 경계, 청동 상자 로어가 함께 조립됐다. match 입력은 로어 ID 1개, 단순 인사는 0개였다. 파일: `initial-prompt-preview.json`, `lore-nonmatch-preview.json`. 이 endpoint 증거는 아직 실제 chat Provider 전달이나 Inspector UI의 증거가 아니다.
- 성공 RP 턴 수는 여전히 **0**. 기능 표의 UI 및 장기 gate를 PASS로 바꾸지 않았다.

## 재개 조건 및 차단 판정

연속된 세 목표 턴에서 브라우저 연결 부재가 확인됐다. 첫 턴은 서버와 연결 보조 환경 준비, 둘째 턴은 실제 Vibe 생성·저장 및 구성 연결로 진전했다. 셋째 턴에는 같은 차단 조건을 재확인했다. 실행 프로세스나 앱 health 실패가 아니라 실제 화면을 조작할 수 있는 브라우저 도구 연결이 없는 환경 제약이다.

마지막 재조회에서도 `cua.getState()`는 `apps=[]`, `browsers=[]`였다. PID 14375/14523과 8011/8012 listener는 살아 있고 health는 정상이다. 실제 세션은 `status=draft`, `messages=[]`다. 준비 요청을 실제 대화로 계산하지 않으며 성공 턴은 0개다.

남은 전체 기능 화면, 스트리밍/Stop, 인물·장면의 실제 상호작용과 생성·소멸, 51턴 및 history trimming 이후 맥락 유지 검증은 브라우저가 연결되어야 요청한 방법으로 진행할 수 있다. 추가 REST 준비나 스크립트 반복을 이 완료 조건의 대체 증거로 사용하지 않는다.

재개 조건: 이 작업 환경의 실제 브라우저를 Codex 컴퓨터 사용 도구에 연결하고 `http://127.0.0.1:8011`을 열 수 있어야 한다. 연결 후 기존 서버/health와 세션을 재확인하고 기능 표의 미완료 항목부터 진행한다. 연결 보조 서버와 분리된 테스트 데이터는 보존했다. 제품 소스 변경, commit, push는 수행하지 않았다.

### 사용자 UI 우선 요청 이후

연결된 Chrome의 실제 앱 화면을 확인했다. 사용자가 먼저 요청한 채팅 입력 폭과 전체 UI 배치를 점검·수정했으며 증거는 `ui_layout_2026-10-02.md`에 기록했다. 위 BLOCKED 기록은 연결 전 시점의 이력이다. 현재 브라우저 부재를 잔여 차단 사유로 사용하지 않는다. 제품 UI 소스 수정이 생겼으며 commit/push는 수행하지 않았다. 51개 성공 RP 턴과 생성·소멸/맥락 유지 전체 gate는 여전히 별도 미완료다.
