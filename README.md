# chitchat

## 🇰🇷 한국어

### 소개

`chitchat`은 Provider, 모델, 모델 파라미터, 사용자 페르소나, AI 페르소나, 로어북, 세계관, 프롬프트 조합 순서를 저장하고 조합해 대화 세션을 실행하는 Python 크로스플랫폼 로컬 AI 채팅 앱입니다. FastAPI 백엔드와 브라우저 SPA 프론트엔드로 구성됩니다.

### 주요 기능

- **다중 Provider 지원**: Gemini, OpenRouter, LM Studio를 하나의 인터페이스로 사용
- **모델 Capability 기반 설정**: 모델별 파라미터 자동 검증 및 v2 로드맵(지원 파라미터 UI 동적 노출) 준비
- **프롬프트 조립 시스템**: AI 페르소나, 로어북, 세계관, 사용자 페르소나를 조합하여 프롬프트 생성
- **Vibe Fill AI 자동 생성 (v0.2)**: 짧은 바이브 텍스트를 바탕으로 AI 캐릭터, 로어북, 10개 카테고리의 세계관 엔트리를 자동 생성
- **프롬프트 Inspector**: 실제 요청 직전 조합된 프롬프트와 로어북 매칭 결과를 실시간 검증
- **스트리밍 채팅 및 비스트리밍 지원**: 실시간 WebSocket 스트리밍, Stop 취소·30초 Keepalive, `streaming_enabled` 비스트리밍 전환 지원
- **안전한 키 저장**: 홈 폴더 앱 데이터의 로컬 암호화 저장소로 API Key 평문 저장 방지
- **ES6 모듈 아키텍처**: 이벤트 위임 기반 프론트엔드, StateStore 중앙 상태 관리
- **동적 월드 & VibeSmith 심리 루프 (v1.2+)**: canonical AIPersona, 32/64 FIFO 퇴거 `SceneState`, 멀티캐릭터 심리 정책·`topic_comfort`·`active_defense_strategy`, SQLite 연관 기억 검색(`memories` 아카이브 보존), 64메시지+ `rolling_digest`, 한국어 가중 2단계 컨텍스트 예산 및 자동 축소 재시도
- **플레이어 개입·복구 제어**: 턴 직전 ZSTD 스냅샷 기반 되감기(`rewind`), 재생성(`regenerate`), 후처리 재시도(`retry-analysis`), 장면·동적 상태 수동 편집/초기화, 세션 중도 프로필 전환
- **채팅 중심 B&W 워크스페이스**: 3-존 채팅 화면(`세션 레일`·`채팅 스테이지`·`동적 월드 정보 패널`), 활성 세션·WebSocket을 끊지 않는 클릭 오픈 설정 오버레이(`#settings-panel`, `Ctrl+,`), 미니멀리즘 Monochrome Editorial B&W 라이트/다크 이중 테마 및 단색 SVG 크롬

### 기술 스택

- Python 3.13 | FastAPI + uvicorn | SQLAlchemy + SQLite | Pydantic v2 | httpx | cryptography

### 설치 및 실행

메뉴형 런처 스크립트를 사용하면 가상환경 설정, 앱 실행, 코드 검증, PyInstaller 빌드를 간편하게 수행할 수 있습니다.

- **Linux**: `./chitchat.sh`
- **Windows**: `chitchat.bat` (더블 클릭 또는 터미널 실행)

수동으로 실행하려면 다음 명령을 사용합니다:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
python -m chitchat.main
```

자세한 설치 가이드는 [BUILD_GUIDE.md](BUILD_GUIDE.md)를 참고하세요.

> 💡 **v1.0.0 안내**: v1.0.0부터 PySide6 → FastAPI + 브라우저 SPA로 전환되었습니다. 앱 시작 시 `http://localhost:8000`에서 접속합니다.

---

## 🇺🇸 English

### Introduction

`chitchat` is a Python cross-platform local AI chat application that stores and combines Providers, models, model parameters, user personas, AI personas, lorebooks, worldbooks, and prompt assembly orders to run conversation sessions. It consists of a FastAPI backend and a browser-based SPA frontend.

### Key Features

- **Multi-Provider Support**: Use Gemini, OpenRouter, and LM Studio through a single interface
- **Model Capability-Based Settings**: Automatic validation of parameters per model and preparation for v2 roadmap (dynamic UI parameter exposure)
- **Prompt Assembly System**: Combine AI personas, lorebooks, worldbooks, and user personas to build prompts
- **Vibe Fill AI Auto-Generation (v0.2)**: Automatically generate AI characters, lorebooks, and worldbook entries across 10 categories based on brief vibe texts
- **Prompt Inspector**: Verify assembled prompts and lorebook matching results before each request
- **Streaming & Non-Streaming Chat**: Real-time WebSocket streaming with Stop cancellation, 30s keepalive, and `streaming_enabled` toggle
- **Secure Key Storage**: Avoid plaintext API key storage with a local encrypted store in the user app data folder
- **ES6 Module Architecture**: Event delegation-based frontend with centralized StateStore management
- **Dynamic World & VibeSmith Psychology Loop (v1.2+)**: Canonical AI personas, FIFO-evicting `SceneState`, multi-character psychology (`topic_comfort`, `active_defense_strategy`), SQLite associative memory retrieval with archival preservation, rolling digest for 64+ messages, and Korean-weighted 2-stage context budgeting with overflow shrink retry
- **Player Intervention & Recovery Controls**: Pre-turn ZSTD snapshot rewind, regenerate, post-turn retry-analysis, manual scene/dynamic state editing & reset, and mid-session profile switching
- **Chat-First B&W Workspace**: 3-zone chat workspace (session rail, centered chat stage, dynamic world info panel), click-open settings overlay (`#settings-panel`, `Ctrl+,`) keeping active sessions & WebSockets alive, and Monochrome Editorial B&W light/dark themes with monochrome SVG chrome

### Tech Stack

- Python 3.13 | FastAPI + uvicorn | SQLAlchemy + SQLite | Pydantic v2 | httpx | cryptography

### Installation & Running

You can use the menu-driven launcher scripts to set up the virtual environment, run the app, run checks, and build packages:

- **Linux**: `./chitchat.sh`
- **Windows**: `chitchat.bat` (double-click or run in terminal)

To run manually:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
python -m chitchat.main
```

See [BUILD_GUIDE.md](BUILD_GUIDE.md) for the full installation guide.

> 💡 **v1.0.0 Notice**: Starting from v1.0.0, the app has migrated from PySide6 to FastAPI + browser SPA. Access via `http://localhost:8000` after startup.

---

## 🇯🇵 日本語

### はじめに

`chitchat`は、Provider、モデル、モデルパラメータ、ユーザーペルソナ、AIペルソナ、ロアブック、ワールドブック、プロンプト組み立て順序を保存・組み合わせて会話セッションを実行するPythonクロスプラットフォームローカルAIチャットアプリです。FastAPIバックエンドとブラウザSPAフロントエンドで構成されています。

### 主な機能

- **マルチProvider対応**: Gemini、OpenRouter、LM Studioを単一インターフェースで使用
- **モデルCapabilityベースの設定**: モデル別パラメータ自動検証およびv2ロードマップ（サポートパラメータUI動的露出）の準備
- **プロンプト組み立てシステム**: AIペルソナ、ロアブック、ワールドブック、ユーザーペルソナを組み合わせてプロンプトを生成
- **プロンプトInspector**: リクエスト直前に組み立てられたプロンプトとロアブックマッチング結果をリアルタイム検証
- **ストリーミング＆非ストリーミングチャット**: リアルタイムWebSocketストリーミング、Stopキャンセル、30秒Keepalive、`streaming_enabled` 切替対応
- **安全なキー保管**: ユーザーのアプリデータフォルダー内のローカル暗号化ストアでAPIキーの平文保存を防止
- **ES6モジュールアーキテクチャ**: イベント委任ベースのフロントエンド、StateStore中央状態管理
- **動的ワールド＆VibeSmith心理ループ (v1.2+)**: canonical AI Persona、FIFO退去付き `SceneState`、マルチキャラ心理モデル（`topic_comfort`・`active_defense_strategy`）、SQLite連想記憶検索、64メッセージ超の `rolling_digest`、2段階コンテキスト予算管理
- **プレイヤー介入・復元コントロール**: ターン直前ZSTDスナップショットによる巻き戻し（rewind）・再生成（regenerate）・後処理再試行（retry-analysis）、場面/動的状態の手動編集・初期化、セッション途中でのプロフィール切替
- **チャット中心B&Wワークスペース**: 3ゾーンチャット画面、アクティブセッションとWebSocketを維持するクリック開閉式設定オーバーレイ（`#settings-panel`、`Ctrl+,`）、Monochrome Editorial B&W ライト/ダーク二重テーマ

### インストールと実行

メニュー型ランチャースクリプトを使用すると、仮想環境のセットアップ、アプリ起動、コード検証、PyInstaller ビルドを簡単に実行できます。

- **Linux**: `./chitchat.sh`
- **Windows**: `chitchat.bat`

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
python -m chitchat.main
```

> 💡 **v1.0.0 お知らせ**: v1.0.0からPySide6 → FastAPI + ブラウザSPAに移行しました。起動後、`http://localhost:8000`でアクセスしてください。

---

## 🇹🇼 繁體中文

### 簡介

`chitchat` 是一款 Python 跨平台本地 AI 聊天應用程式，可儲存並組合 Provider、模型、模型參數、使用者角色、AI 角色、知識庫、世界觀和提示詞組裝順序來執行對話工作階段。由 FastAPI 後端和瀏覽器 SPA 前端組成。

### 主要功能

- **多 Provider 支援**: 透過單一介面使用 Gemini、OpenRouter 和 LM Studio
- **基於模型能力的設定**: 各模型參數自動驗證及v2藍圖（動態呈現支援參數UI）準備
- **提示詞組裝系統**: 組合 AI 角色、知識庫、世界觀和使用者角色來建立提示詞
- **提示詞檢查器**: 在每次請求前驗證組裝的提示詞和知識庫匹配結果
- **串流與非串流聊天**: 即時 WebSocket 串流回應、停止取消、30 秒 Keepalive 與 `streaming_enabled` 切換支援
- **安全金鑰儲存**: 使用者應用資料夾中的本機加密儲存區，避免 API 金鑰以明文儲存
- **ES6 模組架構**: 事件委派式前端與 StateStore 集中狀態管理
- **動態世界與 VibeSmith 心理迴圈 (v1.2+)**: canonical AI 角色、支援 FIFO 淘汰的 `SceneState`、多角色心理模型（`topic_comfort`、`active_defense_strategy`）、SQLite 關聯記憶檢索、64 則訊息以上 `rolling_digest` 與兩階段情境預算控管
- **玩家介入與復原控制**: 基於回合前 ZSTD 快照的倒帶（rewind）、重新生成（regenerate）、後處理重試（retry-analysis）、場景與動態狀態手動編輯/重置，以及對話中途切換設定檔
- **聊天優先 B&W 工作區**: 三區聊天介面、不中斷作用中工作階段與 WebSocket 的點擊式設定面板（`#settings-panel`、`Ctrl+,`），以及極簡黑白（Monochrome Editorial B&W）亮/暗雙主題

### 安裝與執行

可使用選單式啟動腳本快速完成虛擬環境建置、啟動應用程式、程式碼檢查與 PyInstaller 打包：

- **Linux**: `./chitchat.sh`
- **Windows**: `chitchat.bat`

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
python -m chitchat.main
```

> 💡 **v1.0.0 更新公告**: 從 v1.0.0 開始，應用程式已從 PySide6 遷移至 FastAPI + 瀏覽器 SPA。啟動後透過 `http://localhost:8000` 存取。

---

## 🇨🇳 简体中文

### 简介

`chitchat` 是一款 Python 跨平台本地 AI 聊天应用程序，可存储并组合 Provider、模型、模型参数、用户角色、AI 角色、知识库、世界观和提示词组装顺序来执行对话会话。由 FastAPI 后端和浏览器 SPA 前端组成。

### 主要功能

- **多 Provider 支持**: 通过单一界面使用 Gemini、OpenRouter 和 LM Studio
- **基于模型能力的设置**: 各模型参数自动验证及v2路线图（动态展示支持参数UI）准备
- **提示词组装系统**: 组合 AI 角色、知识库、世界观和用户角色来构建提示词
- **提示词检查器**: 在每次请求前验证组装的提示词和知识库匹配结果
- **流式与非流式聊天**: 实时 WebSocket 流式响应、停止取消、30 秒 Keepalive 及 `streaming_enabled` 切换支持
- **安全密钥存储**: 使用用户应用数据文件夹中的本地加密存储，避免 API 密钥明文保存
- **ES6 模块架构**: 事件委托式前端与 StateStore 集中状态管理
- **动态世界与 VibeSmith 心理闭环 (v1.2+)**: canonical AI 角色、支持 FIFO 淘汰的 `SceneState`、多角色心理模型（`topic_comfort`、`active_defense_strategy`）、SQLite 关联记忆检索、64 条消息以上 `rolling_digest` 与两阶段上下文预算管理
- **玩家干预与恢复控制**: 基于回合前 ZSTD 快照的回退（rewind）、重新生成（regenerate）、后处理重试（retry-analysis）、场景与动态状态手动编辑/重置，以及会话中途切换配置
- **聊天优先 B&W 工作区**: 三区聊天界面、不中断活动会话与 WebSocket 的点击式设置浮层（`#settings-panel`、`Ctrl+,`），以及极简黑白（Monochrome Editorial B&W）明/暗双主题

### 安装与运行

可使用菜单式启动脚本快速完成虚拟环境配置、启动应用、代码检查与 PyInstaller 打包：

- **Linux**: `./chitchat.sh`
- **Windows**: `chitchat.bat`

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
python -m chitchat.main
```

> 💡 **v1.0.0 更新公告**: 从 v1.0.0 开始，应用程序已从 PySide6 迁移至 FastAPI + 浏览器 SPA。启动后通过 `http://localhost:8000` 访问。

---

## License

MIT License — 자세한 내용은 [LICENSE](LICENSE) 파일을 참고하세요.

## Contributing

기여를 환영합니다! 이슈를 생성하거나 Pull Request를 제출해 주세요.

- **버그 리포트**: GitHub Issues에 등록
- **기능 제안**: Discussion 또는 Issue로 제안
- **코드 기여**: Fork → Branch → PR 패턴
- **커밋 메시지**: [Conventional Commits](https://www.conventionalcommits.org/) 형식 준수
