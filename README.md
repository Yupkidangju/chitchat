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
- **스트리밍 채팅**: 실시간 스트리밍 응답과 Stop 취소 지원
- **안전한 키 저장**: 홈 폴더 앱 데이터의 로컬 암호화 저장소로 API Key 평문 저장 방지
- **ES6 모듈 아키텍처 (v1.1.1)**: 이벤트 위임 기반 프론트엔드, StateStore 중앙 상태 관리
- **유기적 RP 턴 상태 (v1.2.0)**: canonical AIPersona, bounded Scene/Dynamic continuity, TurnResult, 전체 context budget을 다음 프롬프트와 연결하고 Inspector로 검증

### 기술 스택

- Python 3.13 | FastAPI + uvicorn | SQLAlchemy + SQLite | Pydantic v2 | httpx | cryptography

### 설치 및 실행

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
- **Streaming Chat**: Real-time streaming responses with Stop cancellation support
- **Secure Key Storage**: Avoid plaintext API key storage with a local encrypted store in the user app data folder
- **ES6 Module Architecture (v1.1.1)**: Event delegation-based frontend, centralized StateStore management
- **Organic RP Turn State (v1.2.0)**: Connect canonical AI personas, bounded scene/dynamic continuity, TurnResult, and a total context budget to the next prompt with Inspector verification

### Tech Stack

- Python 3.13 | FastAPI + uvicorn | SQLAlchemy + SQLite | Pydantic v2 | httpx | cryptography

### Installation & Running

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
- **ストリーミングチャット**: リアルタイムストリーミング応答とStopキャンセル対応
- **安全なキー保管**: ユーザーのアプリデータフォルダー内のローカル暗号化ストアでAPIキーの平文保存を防止
- **ES6モジュールアーキテクチャ (v1.1.1)**: イベント委任ベースのフロントエンド、StateStore中央状態管理
- **有機的なRPターン状態 (v1.2.0)**: canonical AI Persona、上限付きScene/Dynamic continuity、TurnResult、全体context budgetを次のpromptへ接続し、Inspectorで検証

### インストールと実行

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
- **串流聊天**: 即時串流回應，支援停止取消
- **安全金鑰儲存**: 使用者應用資料夾中的本機加密儲存區，避免 API 金鑰以明文儲存
- **ES6 模組架構 (v1.1.1)**: 事件委派式前端，StateStore 集中狀態管理
- **有機 RP 回合狀態 (v1.2.0)**: 將 canonical AI 角色、具上限的 Scene/Dynamic continuity、TurnResult 與整體 context budget 連接到下一次提示詞，並由 Inspector 驗證

### 安裝與執行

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
- **流式聊天**: 实时流式响应，支持停止取消
- **安全密钥存储**: 使用用户应用数据文件夹中的本地加密存储，避免 API 密钥明文保存
- **ES6 模块架构 (v1.1.1)**: 事件委托式前端，StateStore 集中状态管理
- **有机 RP 回合状态 (v1.2.0)**: 将 canonical AI 角色、有上限的 Scene/Dynamic continuity、TurnResult 与整体 context budget 连接到下一次提示词，并由 Inspector 验证

### 安装与运行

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
