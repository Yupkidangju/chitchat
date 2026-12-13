// frontend/js/pages/chat_composer.js
// [v1.0.0] 채팅 메시지 전송 + 스트리밍 + Inspector 모듈 — DD-11 모듈 분리
//
// WebSocket 연결, 메시지 전송/수신, 동적 상태 갱신,
// 프롬프트 Inspector 렌더링을 담당한다.
// chat_session.js의 selectSession()에서 connectWebSocket()을 호출한다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';

import { getState, setState } from '../store.js';

import {
  createLinkedAbortController,
  enforceMessageDomLimit,
  formatTurnResultStatus,
  getSessionGeneration,
  getSessionSignal,
  isCurrentSession,
  registerRenderedMessageId,
  syncRegenerateButtons,
} from './chat_utils.js';

// WebSocket 인스턴스 및 패널별 최신 요청 취소 컨트롤러 — 모듈 스코프
let chatWebSocket = null;
let websocketGeneration = 0;
let isAnalyzingTurn = false;
let isCancelPending = false;
let isActionInFlight = false;
const characterNameById = new Map();
let lastSceneState = null;
const lastDynamicCharacters = new Map();
let dynamicStateRequest = null;
let sceneStateRequest = null;
let snapshotRequest = null;
let turnResultRequest = null;

/**
 * R2-H08: 세션 전환 또는 활성 세션 삭제 시 모듈 스코프 상태 캐시와 진행 중 요청을 완전히 초기화한다.
 */
export function resetSessionComposerCaches() {
  lastSceneState = null;
  characterNameById.clear();
  lastDynamicCharacters.clear();
  isActionInFlight = false;
  isCancelPending = false;
  isAnalyzingTurn = false;
  for (const req of [dynamicStateRequest, sceneStateRequest, snapshotRequest, turnResultRequest]) {
    req?.controller.abort();
    req?.cleanup();
  }
  dynamicStateRequest = null;
  sceneStateRequest = null;
  snapshotRequest = null;
  turnResultRequest = null;
}

function replaceRequestController(prev, parentSignal) {
  prev?.controller.abort();
  prev?.cleanup();
  return createLinkedAbortController(parentSignal);
}

function resolveCharacterName(characterId, responseNames = null) {
  if (!characterId) return '';
  return responseNames?.[characterId] || characterNameById.get(characterId) || characterId;
}

function ensureReconnectButton(sessionId) {
  const area = document.getElementById('chat-input-area');
  if (!area || !sessionId || document.getElementById('btn-ws-reconnect')) return;
  const host = area.querySelector('.chat-composer-inner') || area;
  const reconnect = document.createElement('button');
  reconnect.type = 'button';
  reconnect.id = 'btn-ws-reconnect';
  reconnect.className = 'btn btn-sm';
  reconnect.textContent = '다시 연결';
  reconnect.addEventListener('click', () => connectWebSocket(sessionId, {
    generation: getSessionGeneration(),
    signal: getSessionSignal(),
  }));
  host.appendChild(reconnect);
}

function setWsStatus(state, label) {
  const badge = document.getElementById('ws-status-badge');
  const text = document.getElementById('ws-status-text');
  if (badge) {
    badge.classList.remove('connected', 'connecting', 'disconnected');
    if (state) badge.classList.add(state);
  }
  if (text) text.textContent = label;
}

const WS_ERROR_LABELS = {
  PROVIDER_AUTH_FAILED: '인증 오류',
  PROVIDER_AUTH_ERROR: '인증 오류',
  AUTH_ERROR: '인증 오류',
  PROVIDER_KEY_REQUIRED: 'API Key 필요',
  PROVIDER_PAYMENT_REQUIRED: '크레딧/결제 필요',
  PAYMENT_REQUIRED: '크레딧/결제 필요',
  PROVIDER_MODEL_NOT_FOUND: '모델을 찾을 수 없음',
  MODEL_NOT_FOUND: '모델을 찾을 수 없음',
  PROVIDER_RATE_LIMITED: '요청 한도 초과',
  RATE_LIMITED: '요청 한도 초과',
  PROVIDER_CONTEXT_OVERFLOW: '컨텍스트 한도 초과',
  CONTEXT_OVERFLOW: '컨텍스트 한도 초과',
  PROVIDER_BAD_REQUEST: '잘못된 API 요청',
  BAD_REQUEST: '잘못된 API 요청',
  PROVIDER_CONNECTION_FAILED: '공급자 연결 실패',
  PROVIDER_CONNECTION_ERROR: '공급자 연결 실패',
  CONNECTION_ERROR: '공급자 연결 실패',
  PROVIDER_DISABLED: '공급자 비활성화',
  PROVIDER_TIMEOUT: '응답 시간 초과',
  STREAM_TIMEOUT: '응답 시간 초과',
  STREAM_CANCELLED: '응답 중지됨',
};

/**
 * PROV-H08: 백엔드 세분화 WS 에러(code/status_code/content)를 누락 없이 사용자 안내 텍스트로 정규화한다.
 */
function formatWsErrorNotice(data) {
  const code = String(data?.code || '').trim();
  const detail = String(data?.content || data?.message || '알 수 없는 오류가 발생했습니다.').trim();
  let label = WS_ERROR_LABELS[code] || '';
  if (!label && data?.status_code) {
    const status = Number(data.status_code);
    if (status === 401 || status === 403) label = '인증 오류';
    else if (status === 402) label = '크레딧/결제 필요';
    else if (status === 404) label = '모델을 찾을 수 없음';
    else if (status === 429) label = '요청 한도 초과';
    else if (status === 400) label = '잘못된 API 요청';
  }
  const roleTitle = label ? `오류 · ${label}` : '오류';
  const toastType = code === 'STREAM_CANCELLED'
    ? 'info'
    : (code === 'PROVIDER_RATE_LIMITED' || code === 'RATE_LIMITED' || code === 'PROVIDER_DISABLED'
      ? 'warning'
      : 'error');
  const displayText = label && !detail.includes(label) ? `[${label}] ${detail}` : detail;
  return { roleTitle, displayText, toastType, code };
}

function setAnalyzingBarVisible(visible) {
  const bar = document.getElementById('analyzing-status-bar');
  if (bar) bar.classList.toggle('visible', Boolean(visible));
}

function attachAssistantActions(messageEl, messageId, statusCode, fallbackText = null) {
  if (!messageEl) return;
  messageEl.querySelector('.turn-status-analyzing')?.remove();
  if (messageId) messageEl.dataset.msgId = messageId;

  let actions = messageEl.querySelector('.message-actions');
  if (!actions) {
    actions = document.createElement('div');
    actions.className = 'message-actions';
    messageEl.appendChild(actions);
  }
  actions.replaceChildren();

  if (messageId) {
    const promptBtn = document.createElement('button');
    promptBtn.type = 'button';
    promptBtn.className = 'btn-show-prompt';
    promptBtn.dataset.promptMsgId = messageId;
    promptBtn.textContent = '프롬프트';
    actions.appendChild(promptBtn);

    const turnBtn = document.createElement('button');
    turnBtn.type = 'button';
    turnBtn.className = 'btn-show-turn-result';
    turnBtn.dataset.turnMsgId = messageId;
    turnBtn.textContent = '턴 분석';
    actions.appendChild(turnBtn);

    if (statusCode === 'failed' || statusCode === 'partial') {
      const retryBtn = document.createElement('button');
      retryBtn.type = 'button';
      retryBtn.className = 'btn-retry-analysis';
      retryBtn.dataset.retryMsgId = messageId;
      retryBtn.textContent = '재분석';
      actions.appendChild(retryBtn);
    }

    const rewindBtn = document.createElement('button');
    rewindBtn.type = 'button';
    rewindBtn.className = 'btn-rewind';
    rewindBtn.dataset.rewindMsgId = messageId;
    rewindBtn.textContent = '되감기';
    actions.appendChild(rewindBtn);
  }

  const formatted = formatTurnResultStatus(statusCode);
  if (formatted || fallbackText) {
    const status = document.createElement('span');
    status.className = 'turn-status';
    if (formatted) {
      status.classList.add(`turn-status-${formatted.modifier}`);
      status.textContent = fallbackText || formatted.text;
    } else {
      status.classList.add('turn-status-failed');
      status.textContent = fallbackText;
    }
    actions.appendChild(status);
  }
  syncRegenerateButtons(messageEl.parentElement);
}

export function disconnectWebSocket() {
  websocketGeneration += 1;
  isAnalyzingTurn = false;
  setAnalyzingBarVisible(false);
  if (chatWebSocket) {
    chatWebSocket.onopen = null;
    chatWebSocket.onmessage = null;
    chatWebSocket.onclose = null;
    chatWebSocket.onerror = null;
    chatWebSocket.close();
    chatWebSocket = null;
  }
  setWsStatus('', '대기');
  _restoreSendButton();
}

// R2-H11: Light/Dark 테마별 고대비 CSS 변수 토큰 매핑 (Dark Mode 1.00:1 불가시 해소)
const BLOCK_COLORS = {
  system_base: 'var(--block-1)',
  scene_state: 'var(--block-2)',
  dynamic_state: 'var(--block-3)',
  ai_persona: 'var(--block-4)',
  user_persona: 'var(--block-5)',
  worldbook: 'var(--block-6)',
  lorebook: 'var(--block-7)',
  chat_history: 'var(--block-8)',
  current_input: 'var(--block-9)',
};
const RELATIONSHIP_COLORS = [
  'var(--accent-primary)', 'var(--accent-primary)', 'var(--accent-primary)', 'var(--accent-primary)',
  'var(--accent-primary)', 'var(--accent-primary)', 'var(--accent-primary)', 'var(--accent-primary)',
];

/**
 * WebSocket으로 채팅 서버에 연결한다.
 * 기존 연결이 있으면 닫고 새로 연결한다.
 * Invariant (FD-07/CRIT-08): ws-capability 응답 직후 generation/currentSessionId가
 * 달라졌으면 소켓 생성을 즉시 중단하여 WS limit=2 누수와 크로스-세션 오염을 막는다.
 */
export async function connectWebSocket(sessionId, { generation, signal } = {}) {
  disconnectWebSocket();
  const wsGen = websocketGeneration;
  const targetGen = generation ?? getSessionGeneration();
  const activeSignal = signal ?? getSessionSignal();

  if (activeSignal?.aborted || !isCurrentSession(sessionId, targetGen)) return;
  setWsStatus('connecting', '연결 중');

  let issued;
  try {
    issued = await apiPost(`/sessions/${sessionId}/ws-capability`, {}, { signal: activeSignal });
  } catch (err) {
    if (err.name === 'AbortError' || activeSignal?.aborted) return;
    if (wsGen !== websocketGeneration || !isCurrentSession(sessionId, targetGen)) return;
    setWsStatus('disconnected', '연결 끊김');
    showToast(`WebSocket 연결 준비 실패: ${err.message}`, 'error', 5000);
    return;
  }

  // ws-capability 완료 시점에 세션이 전환되었거나 취소되었으면 즉시 중단
  if (
    activeSignal?.aborted
    || wsGen !== websocketGeneration
    || !isCurrentSession(sessionId, targetGen)
  ) {
    return;
  }

  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
  const wsUrl = `${scheme}://${window.location.host}/api/ws/chat/${sessionId}`;
  const socket = new WebSocket(wsUrl, ['chitchat', issued.capability]);
  chatWebSocket = socket;

  const isCurrentSocket = () => (
    wsGen === websocketGeneration
    && socket === chatWebSocket
    && isCurrentSession(sessionId, targetGen)
  );

  socket.onmessage = (event) => {
    if (!isCurrentSocket()) return;
    const data = JSON.parse(event.data);

    // FD-02 WS Keepalive: 30s 유휴 ping에 즉시 pong 응답
    if (data.type === 'ping') {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'pong' }));
      }
      return;
    }

    const messagesEl = document.getElementById('chat-messages');
    if (!messagesEl) return;

    if (data.type === 'chunk') {
      // 스트리밍 청크 — AI 메시지에 추가
      let aiMsg = messagesEl.querySelector('.message-streaming');
      if (!aiMsg) {
        aiMsg = document.createElement('div');
        aiMsg.className = 'message message-assistant message-streaming';
        aiMsg.innerHTML = '<div class="message-role">AI</div><div class="message-content"></div>';
        messagesEl.appendChild(aiMsg);
        enforceMessageDomLimit(messagesEl);
      }
      aiMsg.querySelector('.message-content').textContent += data.content;
      messagesEl.scrollTop = messagesEl.scrollHeight;
    } else if (data.type === 'analyzing') {
      // FD-02: AI 응답 DB 커밋 완료 후 후처리 단계 진입 — 이후 취소 시 완료된 응답 보존
      isAnalyzingTurn = true;
      setAnalyzingBarVisible(true);
      const streamingMsg = messagesEl.querySelector('.message-streaming');
      if (streamingMsg) {
        streamingMsg.classList.remove('message-streaming');
        streamingMsg.classList.add('message-analyzing');
        if (data.message_id) {
          streamingMsg.dataset.msgId = data.message_id;
          registerRenderedMessageId(data.message_id);
        }
        let status = streamingMsg.querySelector('.turn-status-analyzing');
        if (!status) {
          status = document.createElement('span');
          status.className = 'turn-status turn-status-analyzing';
          status.setAttribute('role', 'status');
          streamingMsg.appendChild(status);
        }
        status.textContent = '장면·관계 분석 중...';
      }
      messagesEl.scrollTop = messagesEl.scrollHeight;
    } else if (data.type === 'done') {
      // 스트리밍 및 후처리 완료 — 클래스 제거 + 액션 버튼 추가 (Inspector 탭 강제 전환 제거)
      isAnalyzingTurn = false;
      setAnalyzingBarVisible(false);
      const activeMsg = messagesEl.querySelector('.message-analyzing')
        || messagesEl.querySelector('.message-streaming');
      if (activeMsg) {
        activeMsg.classList.remove('message-analyzing', 'message-streaming');
        if (data.message_id) {
          registerRenderedMessageId(data.message_id);
          attachAssistantActions(
            activeMsg,
            data.message_id,
            data.turn_result_status || 'no_change',
          );
        } else {
          activeMsg.querySelector('.turn-status-analyzing')?.remove();
        }
      }
      refreshDynamicState({ sessionId, generation: targetGen, signal: activeSignal });
      refreshSceneState({ sessionId, generation: targetGen, signal: activeSignal });
      _restoreSendButton();
    } else if (data.type === 'error') {
      setAnalyzingBarVisible(false);
      // R2-H07: analyzing 상태이거나 data.committed === true로 이미 DB 커밋된 응답은 본문을 보존하고 failed(재분석 노출)로 전환한다.
      const committedMsg = messagesEl.querySelector('.message-analyzing')
        || (data.committed && data.message_id
          ? (messagesEl.querySelector(`.message[data-msg-id="${CSS.escape(data.message_id)}"]`)
            || messagesEl.querySelector('.message-streaming'))
          : null);
      if (committedMsg) {
        committedMsg.classList.remove('message-analyzing', 'message-streaming');
        const msgId = committedMsg.dataset.msgId || data.message_id || '';
        if (msgId) registerRenderedMessageId(msgId);
        attachAssistantActions(
          committedMsg,
          msgId,
          'failed',
          '후처리 중단 · 응답 보존됨',
        );
        showToast(data.content || '후처리가 중단되었으며 AI 응답은 보존되었습니다.', 'warning', 4000);
      } else {
        const { roleTitle, displayText, toastType } = formatWsErrorNotice(data);
        const streamingMsg = messagesEl.querySelector('.message-streaming');
        if (streamingMsg) {
          streamingMsg.classList.remove('message-streaming');
          streamingMsg.classList.add('message-error');
          streamingMsg.setAttribute('role', 'alert');
          const roleEl = streamingMsg.querySelector('.message-role');
          if (roleEl) roleEl.textContent = roleTitle;
          streamingMsg.querySelector('.message-content').textContent = displayText;
        } else {
          const errMsg = document.createElement('div');
          errMsg.className = 'message message-assistant message-error';
          errMsg.setAttribute('role', 'alert');
          errMsg.innerHTML = `<div class="message-role">${escapeHtml(roleTitle)}</div><div class="message-content">${escapeHtml(displayText)}</div>`;
          messagesEl.appendChild(errMsg);
        }
        showToast(displayText, toastType, toastType === 'info' ? 3500 : 6000);
      }
      isAnalyzingTurn = false;
      messagesEl.scrollTop = messagesEl.scrollHeight;
      _restoreSendButton();
    }
  };

  socket.onopen = () => {
    if (!isCurrentSocket()) {
      socket.onopen = null;
      socket.onmessage = null;
      socket.onclose = null;
      socket.onerror = null;
      socket.close();
      return;
    }
    setWsStatus('connected', '연결됨');
    document.getElementById('btn-ws-reconnect')?.remove();
  };

  socket.onclose = () => {
    if (!isCurrentSocket()) return;
    isAnalyzingTurn = false;
    setAnalyzingBarVisible(false);
    setWsStatus('disconnected', '연결 끊김');
    _restoreSendButton();
    showToast('연결이 종료되었습니다. 다시 연결할 수 있습니다.', 'warning', 5000);
    ensureReconnectButton(sessionId);
  };

  socket.onerror = () => {
    if (!isCurrentSocket()) return;
    isAnalyzingTurn = false;
    setAnalyzingBarVisible(false);
    setWsStatus('disconnected', '연결 오류');
    console.error('WebSocket 연결 오류');
    _restoreSendButton();
  };
}

function sendTextToSession(text) {
  if (!text || !chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN) return false;

  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return false;
  const emptyMsg = messagesEl.querySelector('.chat-empty');
  if (emptyMsg) emptyMsg.remove();

  const userMsg = document.createElement('div');
  userMsg.className = 'message message-user';
  userMsg.innerHTML = `<div class="message-role">나</div><div class="message-content">${escapeHtml(text)}</div>`;
  messagesEl.appendChild(userMsg);
  enforceMessageDomLimit(messagesEl);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  chatWebSocket.send(text);

  setState('isStreaming', true);
  isCancelPending = false;
  const sendBtn = document.getElementById('btn-send');
  if (sendBtn) {
    sendBtn.disabled = false;
    sendBtn.textContent = '중지';
    sendBtn.classList.add('btn-stop');
  }
  return true;
}

/**
 * 메시지를 전송한다.
 * 스트리밍 중에는 차단하고, 연결이 끊어졌으면 입력을 보존한 채 재연결 안내를 표시한다.
 */
export function sendMessage() {
  if (getState('isStreaming')) return;
  const input = document.getElementById('chat-input');
  if (!input) return;
  const text = input.value.trim();
  if (!text) return;

  if (!chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN) {
    showToast('채팅 연결이 끊어졌습니다. 다시 연결 버튼을 눌러 재연결하세요.', 'warning', 4500);
    ensureReconnectButton(getState('currentSessionId'));
    return;
  }

  if (sendTextToSession(text)) {
    input.value = '';
  }
}

/**
 * 스트리밍 중지를 요청한다 (R2-H07).
 * 서버 확인(done/error) 또는 연결 종료(onclose/onerror) 전까지 버튼을 비활성화해
 * 조기 복원으로 인한 직후 입력 무음 폐기를 방지한다.
 */
export function stopStreaming() {
  if (!chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN || isCancelPending) return;
  isCancelPending = true;
  const sendBtn = document.getElementById('btn-send');
  if (sendBtn) {
    sendBtn.disabled = true;
    sendBtn.textContent = '중지 요청 중...';
  }
  if (isAnalyzingTurn) {
    showToast('후처리 중지를 요청했습니다. 완료된 AI 응답은 보존됩니다.', 'info', 3000);
  }
  chatWebSocket.send(JSON.stringify({ type: 'cancel' }));
}

/**
 * 전송 버튼을 원래 상태로 복원한다.
 */
function _restoreSendButton() {
  isCancelPending = false;
  setState('isStreaming', false);
  const sendBtn = document.getElementById('btn-send');
  if (sendBtn) {
    sendBtn.disabled = false;
    sendBtn.textContent = '전송';
    sendBtn.classList.remove('btn-stop');
  }
}

/**
 * 현재 세션의 동적 상태를 새로고침한다.
 * store의 currentSessionId 및 sessionGeneration을 검증한다.
 */
export async function refreshDynamicState({ sessionId, generation, signal } = {}) {
  const targetSessionId = sessionId ?? getState('currentSessionId');
  if (!targetSessionId) return;
  const targetGen = generation ?? getSessionGeneration();
  const parentSignal = signal ?? getSessionSignal();
  if (parentSignal?.aborted || !isCurrentSession(targetSessionId, targetGen)) return;

  const body = document.getElementById('tab-state');
  if (!body) return;

  dynamicStateRequest = replaceRequestController(dynamicStateRequest, parentSignal);
  const reqSignal = dynamicStateRequest.controller.signal;

  try {
    const state = await apiGet(`/sessions/${targetSessionId}/dynamic-state`, { signal: reqSignal });
    if (reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen) || !body.isConnected) return;
    if (!state.exists) {
      body.innerHTML = '<p class="text-secondary">동적 상태가 아직 생성되지 않았습니다.</p>';
      return;
    }

    const characters = Array.isArray(state.characters) ? state.characters : [];
    lastDynamicCharacters.clear();
    let html = `
      <div class="panel-actions-bar">
        <button type="button" class="btn btn-sm" data-action="resetState" data-scope="dynamic">동적 초기화</button>
        <button type="button" class="btn btn-sm btn-danger" data-action="resetState" data-scope="all">전체 초기화</button>
      </div>
    `;
    for (const character of characters) {
      if (character.character_id) {
        lastDynamicCharacters.set(character.character_id, character);
      }
      if (character.character_id && character.character_name) {
        characterNameById.set(character.character_id, character.character_name);
      }
      const r = character.relationship;
      const bars = [
        { label: '신뢰', value: r.trust },
        { label: '친밀도', value: r.familiarity },
        { label: '감정 의존', value: r.emotional_reliance },
        { label: '침묵 편안함', value: r.comfort_with_silence },
        { label: '다가감', value: r.willingness_to_initiate },
        { label: '거절 공포', value: r.fear_of_rejection },
        { label: '경계 민감', value: r.boundary_sensitivity },
        { label: '회복력', value: r.repair_ability },
      ];

      html += `
      <section class="character-state">
      <div class="character-state-header">
        <h5>${escapeHtml(String(character.character_name))}</h5>
        <button type="button" class="btn btn-sm" data-action="editDynamicState">편집</button>
      </div>
      <div class="state-meta">
        <span class="badge">턴 ${character.turn_count}</span>
        <span class="badge">${escapeHtml(String(character.emotional_state))}</span>
        ${character.defense_strategy ? `<span class="badge">방어: ${escapeHtml(String(character.defense_strategy))}</span>` : ''}
      </div>
      <div class="relationship-bars">
    `;

      for (const bar of bars) {
        html += `
        <div class="rel-bar">
          <span class="rel-label">${bar.label}</span>
          <div class="rel-track">
            <div class="rel-fill"></div>
          </div>
          <span class="rel-value">${bar.value}</span>
        </div>
      `;
      }
      html += '</div>';

      // 주제별 편안함 (topic_comfort)
      const topicEntries = character.topic_comfort && typeof character.topic_comfort === 'object'
        ? Object.entries(character.topic_comfort)
        : [];
      if (topicEntries.length > 0) {
        html += '<div class="state-section"><h5>주제별 편안함</h5><div class="state-kv-list">';
        for (const [topic, score] of topicEntries) {
          html += `<span class="badge">${escapeHtml(String(topic))}: ${escapeHtml(String(score))}</span>`;
        }
        html += '</div></div>';
      }

      // 최근 이벤트 (events)
      const events = Array.isArray(character.events) ? character.events : [];
      if (events.length > 0) {
        html += '<div class="state-section"><h5>최근 이벤트</h5>';
        for (const ev of events) {
          const turnLabel = ev.turn !== undefined && ev.turn !== null ? `턴 ${ev.turn}` : '';
          html += `<div class="memory-item"><span class="memory-trigger">[${escapeHtml(String(ev.type || 'event'))}]</span> ${escapeHtml(String(ev.description || ''))}${turnLabel ? `<span class="event-meta">(${escapeHtml(turnLabel)})</span>` : ''}</div>`;
        }
        html += '</div>';
      }

      // 기억 목록 (memories + impact/turn)
      const memories = Array.isArray(character.memories) ? character.memories : [];
      if (memories.length > 0) {
        html += '<div class="state-section"><h5>기억</h5>';
        for (const m of memories) {
          const metaParts = [];
          if (m.impact !== undefined && m.impact !== null) metaParts.push(`영향 ${m.impact}`);
          if (m.turn !== undefined && m.turn !== null) metaParts.push(`턴 ${m.turn}`);
          const metaHtml = metaParts.length ? `<span class="memory-meta">(${escapeHtml(metaParts.join(', '))})</span>` : '';
          html += `<div class="memory-item"><span class="memory-trigger">[${escapeHtml(String(m.trigger))}]</span> ${escapeHtml(String(m.content || ''))}${metaHtml}</div>`;
        }
        html += '</div>';
      }
      html += '</section>';
    }

    body.innerHTML = html;
    body.querySelectorAll('.character-state').forEach((section, characterIndex) => {
      const character = characters[characterIndex];
      section.ariaLabel = `${String(character.character_name)} 상태`;
      const editBtn = section.querySelector('[data-action="editDynamicState"]');
      if (editBtn) editBtn.dataset.characterId = character.character_id;
      const values = [
        character.relationship.trust, character.relationship.familiarity,
        character.relationship.emotional_reliance, character.relationship.comfort_with_silence,
        character.relationship.willingness_to_initiate, character.relationship.fear_of_rejection,
        character.relationship.boundary_sensitivity, character.relationship.repair_ability,
      ];
      section.querySelectorAll('.rel-fill').forEach((fill, barIndex) => {
        fill.style.width = `${Number(values[barIndex])}%`;
        fill.style.background = RELATIONSHIP_COLORS[barIndex];
      });
    });
  } catch (err) {
    if (err.name === 'AbortError' || reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen)) return;
    showToast('동적 상태 로드 실패', 'error', 3000);
    if (body.isConnected) {
      body.innerHTML = '<p class="text-secondary">동적 상태를 불러올 수 없습니다</p>';
    }
  }
}

/**
 * [v1.0.0] 프롬프트 스냅샷을 Inspector 탭에 표시한다.
 * designs.md §9.9 프롬프트 Inspector 규격 준수.
 */
export async function showPromptSnapshot(messageId) {
  const currentSessionId = getState('currentSessionId');
  if (!currentSessionId) {
    showToast('선택된 세션이 없습니다.', 'error', 3000);
    return;
  }
  const targetGen = getSessionGeneration();
  const parentSignal = getSessionSignal();
  if (parentSignal?.aborted || !isCurrentSession(currentSessionId, targetGen)) return;

  // Inspector 탭으로 전환 (R2-M07: aria-selected 동기화 포함)
  document.querySelectorAll('.panel-tab').forEach(t => {
    t.classList.remove('active');
    t.ariaSelected = 'false';
  });
  document.querySelectorAll('.panel-tab-body').forEach(b => b.classList.remove('active'));
  const inspectorTab = document.querySelector('[data-tab="inspector"]');
  if (inspectorTab) {
    inspectorTab.classList.add('active');
    inspectorTab.ariaSelected = 'true';
  }
  document.getElementById('tab-inspector')?.classList.add('active');

  // 패널이 접혀있으면 펼침
  const layout = document.getElementById('chat-layout');
  const panel = document.getElementById('dynamic-state-panel');
  if (window.matchMedia('(max-width: 1279px)').matches) {
    panel?.classList.add('mobile-open');
  } else {
    layout?.classList.remove('info-collapsed');
  }
  const headerInfoBtn = document.getElementById('btn-header-info-panel');
  if (headerInfoBtn) headerInfoBtn.ariaExpanded = 'true';

  const inspectorBody = document.getElementById('tab-inspector');
  if (!inspectorBody) return;

  inspectorBody.innerHTML = '<p class="text-secondary" style="text-align:center;">스냅샷 로딩 중...</p>';

  snapshotRequest = replaceRequestController(snapshotRequest, parentSignal);
  const reqSignal = snapshotRequest.controller.signal;

  try {
    const snapshot = await apiGet(`/sessions/${currentSessionId}/messages/${messageId}/snapshot`, { signal: reqSignal });
    if (reqSignal.aborted || !isCurrentSession(currentSessionId, targetGen) || !inspectorBody.isConnected) return;
    inspectorBody.innerHTML = renderInspectorContent(snapshot);
    bindInspectorAttributes(inspectorBody, snapshot);
  } catch (err) {
    if (err.name === 'AbortError' || reqSignal.aborted || !isCurrentSession(currentSessionId, targetGen)) return;
    if (inspectorBody.isConnected) {
      inspectorBody.innerHTML = `
        <div class="inspector-empty">
          <p>스냅샷 로드 실패<br><small>${escapeHtml(err.message)}</small></p>
        </div>
      `;
    }
  }
}

/**
 * [v1.0.0] Inspector 콘텐츠 HTML을 생성한다.
 * 토큰 예산 바, 블록 구성, 로어 매칭, 잘림, 메타 정보를 표시한다.
 */
function renderInspectorContent(snapshot) {
  const totalTokens = snapshot.total_token_estimate || 0;
  const budgetTokens = snapshot.budget_tokens || 0;
  const blocks = snapshot.blocks || [];
  const loreIds = snapshot.matched_lore_entry_ids || [];
  const truncIds = snapshot.truncated_history_message_ids || [];
  const usage = budgetTokens > 0 ? Math.round((totalTokens / budgetTokens) * 100) : 0;

  // 토큰 예산 바 세그먼트 생성
  let segmentsHtml = '';
  let legendHtml = '';
  if (budgetTokens > 0) {
    for (const b of blocks) {
      segmentsHtml += '<div class="token-segment"></div>';
    }
    // 범례 — 고유 kind만
    const seen = new Set();
    for (const b of blocks) {
      if (!seen.has(b.kind)) {
        seen.add(b.kind);
        legendHtml += `<span class="legend-item"><span class="legend-dot"></span>${escapeHtml(String(b.kind))}</span>`;
      }
    }
  }

  let html = '';

  // ① 토큰 예산 바
  html += `
    <div class="token-budget-bar">
      <div class="token-budget-label">
        <span>토큰 사용</span>
        <span class="token-budget-usage">${totalTokens.toLocaleString()} / ${budgetTokens.toLocaleString()} (${usage}%)</span>
      </div>
      <div class="token-budget-track">${segmentsHtml}</div>
      <div class="token-budget-legend">${legendHtml}</div>
    </div>
  `;

  // ② 블록 구성
  html += '<div class="inspector-section"><div class="inspector-section-title">블록 구성</div>';
  for (const b of blocks) {
    html += `
      <div class="block-list-item">
        <span class="block-kind">${escapeHtml(String(b.kind))}</span>
        <span class="block-tokens">${b.token_estimate.toLocaleString()} 토큰</span>
      </div>
    `;
  }
  html += '</div>';

  // ③ 로어 매칭
  if (loreIds.length > 0) {
    html += `<div class="inspector-section"><div class="inspector-section-title">로어 매칭 (${loreIds.length}건)</div>`;
    html += '<div class="id-chip-list">';
    for (const id of loreIds) {
      html += `<span class="id-chip lore">${escapeHtml(id)}</span>`;
    }
    html += '</div></div>';
  }

  // ④ 잘린 히스토리
  if (truncIds.length > 0) {
    html += `<div class="inspector-section"><div class="inspector-section-title">잘린 히스토리 (${truncIds.length}건)</div>`;
    html += '<div class="id-chip-list">';
    for (const id of truncIds) {
      html += `<span class="id-chip truncated">${escapeHtml(id)}</span>`;
    }
    html += '</div></div>';
  }

  const providerMessages = snapshot.provider_messages || [];
  if (providerMessages.length > 0) {
    html += `<div class="inspector-section"><div class="inspector-section-title">실제 Provider payload (${Number(snapshot.provider_payload_bytes || 0)} bytes)</div>`;
    for (const message of providerMessages) {
      html += `<pre class="prompt-payload">[${escapeHtml(String(message.role))}]\n${escapeHtml(String(message.content))}</pre>`;
    }
    html += '</div>';
  }

  // ⑤ 메타 정보
  html += `
    <div class="inspector-section">
      <div class="inspector-section-title">메타</div>
      <div class="inspector-meta">
        <div><strong>프로필:</strong> ${escapeHtml(snapshot.chat_profile_id || '—')}</div>
        <div><strong>모델:</strong> ${escapeHtml(snapshot.model_profile_id || '—')}</div>
        <div><strong>히스토리:</strong> ${snapshot.history_count || 0}건 (잘림 ${snapshot.truncated_count || 0}건)</div>
        <div><strong>생성:</strong> ${escapeHtml(snapshot.created_at_iso || '—')}</div>
      </div>
    </div>
  `;

  return html;
}

function bindInspectorAttributes(container, snapshot) {
  const budgetTokens = Number(snapshot.budget_tokens || 0);
  const totalTokens = Number(snapshot.total_token_estimate || 0);
  const usage = budgetTokens > 0 ? Math.round((totalTokens / budgetTokens) * 100) : 0;
  const usageColor = usage >= 95
    ? 'var(--accent-danger)'
    : (usage >= 80 ? 'var(--warning)' : 'var(--text-primary)');
  const usageElement = container.querySelector('.token-budget-usage');
  if (usageElement) usageElement.style.color = usageColor;

  const blocks = budgetTokens > 0 ? (snapshot.blocks || []) : [];
  container.querySelectorAll('.token-segment').forEach((segment, index) => {
    const block = blocks[index];
    const color = BLOCK_COLORS[block.kind] || 'var(--text-muted)';
    const percent = Math.max(0, Math.min(100, Number(block.token_estimate) / budgetTokens * 100));
    segment.style.width = `${percent}%`;
    segment.style.background = color;
    segment.title = `${String(block.kind)}: ${Number(block.token_estimate)}`;
  });
  const uniqueKinds = [...new Set(blocks.map(block => block.kind))];
  container.querySelectorAll('.legend-dot').forEach((dot, index) => {
    dot.style.background = BLOCK_COLORS[uniqueKinds[index]] || 'var(--text-muted)';
  });
  container.querySelectorAll('.id-chip.lore').forEach((chip, index) => {
    chip.title = String((snapshot.matched_lore_entry_ids || [])[index]);
  });
  container.querySelectorAll('.id-chip.truncated').forEach((chip, index) => {
    chip.title = String((snapshot.truncated_history_message_ids || [])[index]);
  });
}

/**
 * 현재 세션의 장면 상태(SceneState)를 새로고침한다. [v1.2.0]
 */
export async function refreshSceneState({ sessionId, generation, signal } = {}) {
  const targetSessionId = sessionId ?? getState('currentSessionId');
  if (!targetSessionId) return;
  const targetGen = generation ?? getSessionGeneration();
  const parentSignal = signal ?? getSessionSignal();
  if (parentSignal?.aborted || !isCurrentSession(targetSessionId, targetGen)) return;

  const body = document.getElementById('tab-scene');
  if (!body) return;

  sceneStateRequest = replaceRequestController(sceneStateRequest, parentSignal);
  const reqSignal = sceneStateRequest.controller.signal;

  try {
    const state = await apiGet(`/sessions/${targetSessionId}/scene-state`, { signal: reqSignal });
    if (reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen) || !body.isConnected) return;
    lastSceneState = state;
    if (state.character_names && typeof state.character_names === 'object') {
      for (const [charId, charName] of Object.entries(state.character_names)) {
        if (charId && charName) characterNameById.set(charId, String(charName));
      }
    }

    let html = `
      <div class="panel-actions-bar">
        <button type="button" class="btn btn-sm" data-action="editSceneState">장면 편집</button>
        <button type="button" class="btn btn-sm btn-danger" data-action="resetState" data-scope="scene">장면 초기화</button>
      </div>
      <div class="state-meta">
        <span class="badge">Revision ${state.revision}</span>
        <span class="badge">Turn ${state.updated_turn}</span>
      </div>
      <div class="scene-details" style="font-size: 0.85rem; display: flex; flex-direction: column; gap: 0.45rem;">
        <div><strong>장소:</strong> <span>${escapeHtml(state.location || '미정')}</span></div>
        <div><strong>시간대:</strong> <span>${escapeHtml(state.time_label || '미정')}</span></div>
        <div><strong>등장인물:</strong> <span>${escapeHtml(state.present_character_ids.map(id => state.character_names?.[id] || id).join(', ') || '없음')}</span></div>
        <div><strong>상황 요약:</strong> <p style="margin: 0.2rem 0; line-height: 1.45;">${escapeHtml(state.situation_summary || '요약 없음')}</p></div>
      </div>
    `;

    if (state.rolling_digest) {
      html += `<div class="state-section"><h5>장기 대화 요약 (Rolling Digest)</h5><p style="font-size: 0.8rem; line-height: 1.5; white-space: pre-wrap;">${escapeHtml(state.rolling_digest)}</p></div>`;
    }

    if (state.active_events.length > 0) {
      html += '<div class="state-section"><h5>활성 이벤트</h5>';
      for (const e of state.active_events) {
        html += `<div class="event-item">${escapeHtml(e)}</div>`;
      }
      html += '</div>';
    }
    if (state.active_facts.length > 0) {
      html += '<div class="state-section"><h5>확정 사실</h5>';
      for (const fact of state.active_facts) html += `<div class="event-item">${escapeHtml(fact)}</div>`;
      html += '</div>';
    }
    if (state.unresolved_hooks.length > 0) {
      html += '<div class="state-section"><h5>미해결 복선</h5>';
      for (const hook of state.unresolved_hooks) html += `<div class="event-item">${escapeHtml(hook)}</div>`;
      html += '</div>';
    }

    const flagKeys = Object.keys(state.scene_flags);
    if (flagKeys.length > 0) {
      html += '<div class="state-section"><h5>장면 플래그</h5>';
      for (const k of flagKeys) {
        html += `<div class="flag-item"><strong>${escapeHtml(k)}:</strong> ${escapeHtml(String(state.scene_flags[k]))}</div>`;
      }
      html += '</div>';
    }

    body.innerHTML = html;
  } catch (err) {
    if (err.name === 'AbortError' || reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen)) return;
    if (body.isConnected) {
      body.innerHTML = '<p class="text-secondary">장면 상태를 불러올 수 없습니다 (초기화 대기 중).</p>';
    }
  }
}

/**
 * 턴 후처리 결과(TurnResult)를 팝업 모달창으로 표시한다. [v1.2.0]
 */
export async function showTurnResult(messageId) {
  const targetSessionId = getState('currentSessionId');
  const targetGen = getSessionGeneration();
  const parentSignal = getSessionSignal();
  if (!targetSessionId || parentSignal?.aborted || !isCurrentSession(targetSessionId, targetGen)) return;

  let modal = createTopModal('turn-result-modal');

  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 620px;">
      <h3 class="card-title" id="turn-result-title" style="margin-top: 0;">턴 분석 결과</h3>
      <div id="turn-result-content">
        <p style="text-align: center; color: var(--text-secondary);">로딩 중...</p>
      </div>
      <div class="form-actions">
        <button type="button" class="btn" id="btn-close-turn-result">닫기</button>
      </div>
    </div>
  `;

  activateDialog(modal, {
    initialFocus: '#btn-close-turn-result', label: '턴 분석 결과',
  });
  document.getElementById('btn-close-turn-result').addEventListener(
    'click', () => closeDialog(modal, { remove: true }),
  );

  turnResultRequest = replaceRequestController(turnResultRequest, parentSignal);
  const reqSignal = turnResultRequest.controller.signal;

  try {
    const res = await apiGet(`/messages/${messageId}/turn-result`, { signal: reqSignal });
    if (reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen) || !modal.isConnected) return;

    let patchHtml = '<em>없음</em>';
    if (res.scene_patch) {
      const p = res.scene_patch;
      const entered = (p.characters_entered || []).map(id => resolveCharacterName(id, res.character_names));
      const left = (p.characters_left || []).map(id => resolveCharacterName(id, res.character_names));
      const factsAdded = Array.isArray(p.facts_added) ? p.facts_added : [];
      const factsRemoved = Array.isArray(p.facts_removed) ? p.facts_removed : [];
      const hooksAdded = Array.isArray(p.hooks_added) ? p.hooks_added : [];
      const hooksResolved = Array.isArray(p.hooks_resolved) ? p.hooks_resolved : [];
      const evidenceList = Array.isArray(p.evidence) ? p.evidence : [];
      const evidenceHtml = evidenceList.length
        ? `<div style="margin-top: 0.35rem;"><strong>근거 (Evidence ${evidenceList.length}건):</strong>${evidenceList.map(ev => {
            if (ev && typeof ev === 'object') {
              const op = ev.operation ? `[${ev.operation}] ` : '';
              const src = ev.source_message ? `(${ev.source_message}) ` : '';
              const target = ev.canonical_target ? `${ev.canonical_target}: ` : '';
              const span = ev.source_span || ev.normalized_claim || '';
              return `<div class="evidence-item">${escapeHtml(`${op}${src}${target}${span}`)}</div>`;
            }
            return `<div class="evidence-item">${escapeHtml(String(ev))}</div>`;
          }).join('')}</div>`
        : '';

      patchHtml = `
        <div class="patch-details" style="font-size: 0.85rem; padding: 0.6rem; background: var(--bg-tertiary); border: 1px solid var(--border); border-radius: 6px; display: flex; flex-direction: column; gap: 0.25rem;">
          <div><strong>예상 Revision:</strong> ${p.expected_revision}</div>
          ${p.location ? `<div><strong>장소 변경:</strong> ${escapeHtml(p.location)}</div>` : ''}
          ${p.time_label ? `<div><strong>시간대 변경:</strong> ${escapeHtml(p.time_label)}</div>` : ''}
          ${p.situation_summary ? `<div><strong>상황 요약 변경:</strong> ${escapeHtml(p.situation_summary)}</div>` : ''}
          ${entered.length ? `<div><strong>인물 입장:</strong> ${escapeHtml(entered.join(', '))}</div>` : ''}
          ${left.length ? `<div><strong>인물 퇴장:</strong> ${escapeHtml(left.join(', '))}</div>` : ''}
          ${(p.events_added || []).length ? `<div><strong>이벤트 추가:</strong> ${escapeHtml(p.events_added.join(', '))}</div>` : ''}
          ${(p.events_resolved || []).length ? `<div><strong>이벤트 해결:</strong> ${escapeHtml(p.events_resolved.join(', '))}</div>` : ''}
          ${factsAdded.length ? `<div><strong>사실 추가:</strong> ${escapeHtml(factsAdded.join(', '))}</div>` : ''}
          ${factsRemoved.length ? `<div><strong>사실 제거:</strong> ${escapeHtml(factsRemoved.join(', '))}</div>` : ''}
          ${hooksAdded.length ? `<div><strong>복선 추가:</strong> ${escapeHtml(hooksAdded.join(', '))}</div>` : ''}
          ${hooksResolved.length ? `<div><strong>복선 해소:</strong> ${escapeHtml(hooksResolved.join(', '))}</div>` : ''}
          ${Object.keys(p.flags_set || {}).length ? `<div><strong>플래그 설정:</strong> ${escapeHtml(JSON.stringify(p.flags_set))}</div>` : ''}
          ${(p.flags_removed || []).length ? `<div><strong>플래그 제거:</strong> ${escapeHtml(p.flags_removed.join(', '))}</div>` : ''}
          ${evidenceHtml}
        </div>
      `;
    }

    const contentEl = document.getElementById('turn-result-content');
    if (!contentEl) return;
    contentEl.innerHTML = `
      <div style="display: flex; gap: 0.5rem; margin-bottom: 0.8rem; font-size: 0.8rem;">
        <span class="badge">Turn ${res.turn_number}</span>
        <span class="badge">Status: ${escapeHtml(String(res.analysis_status))}</span>
        <span class="badge">Outcome: ${escapeHtml(String(res.outcome))}</span>
      </div>
      ${res.analysis_status === 'failed' ? `<p role="status" class="text-secondary">응답은 보존됐고 상태는 적용되지 않았습니다. ${escapeHtml(res.analysis_error || '')}</p>` : ''}

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>턴 요약:</strong>
        <p style="margin: 0.2rem 0; font-size: 0.9rem; line-height: 1.5;">${escapeHtml(res.summary)}</p>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>플레이어 확정 행동 (Commitments):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.5;">
          ${res.player_commitments.map(c => `<li>${escapeHtml(c)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>NPC 행동:</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.5;">
          ${res.npc_actions.map(a => `<li>${escapeHtml(a)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>확정된 사실 (Established Facts):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.5;">
          ${res.established_facts.map(f => `<li>${escapeHtml(f)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>미해결 복선 (Unresolved Hooks):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.5;">
          ${res.unresolved_hooks.map(h => `<li>${escapeHtml(h)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>적용된 장면 패치 (Scene Patch):</strong>
        <div style="margin-top: 0.2rem;">${patchHtml}</div>
      </div>

      ${res.analysis_error ? `
        <div class="info-section" style="margin-bottom: 0.8rem; color: var(--danger);">
          <strong>분석 오류:</strong>
          <pre style="margin: 0.2rem 0; font-size: 0.8rem; white-space: pre-wrap; font-family: var(--font-mono);">${escapeHtml(res.analysis_error)}</pre>
        </div>
      ` : ''}
      ${res.analysis_status === 'failed' || res.analysis_status === 'partial' ? `
        <div class="form-actions" style="margin-top: 0.5rem;">
          <button type="button" class="btn btn-primary btn-sm" id="btn-modal-retry-analysis">후처리 재분석</button>
        </div>
      ` : ''}
    `;
    const modalRetryBtn = document.getElementById('btn-modal-retry-analysis');
    if (modalRetryBtn) {
      modalRetryBtn.addEventListener('click', async () => {
        closeDialog(modal, { remove: true });
        await retryTurnAnalysis(messageId);
      });
    }

  } catch (err) {
    if (err.name === 'AbortError' || reqSignal.aborted || !isCurrentSession(targetSessionId, targetGen)) return;
    const contentEl = document.getElementById('turn-result-content');
    if (contentEl) {
      contentEl.innerHTML = `
        <p style="text-align: center; color: var(--accent-danger);">결과 로드 실패: ${escapeHtml(err.message)}</p>
      `;
    }
  }
}

// ━━━ Phase 2 (FD-10): 되감기 / 재생성 / 후처리 재시도 / 수동 상태 개입 ━━━

function createTopModal(id) {
  let modal = document.getElementById(id);
  if (modal) closeDialog(modal, { remove: true, restore: false });
  modal = document.createElement('div');
  modal.id = id;
  modal.className = 'modal';
  document.body.appendChild(modal);
  return modal;
}

/**
 * 지정 메시지부터 이후 대화와 상태를 되감는다 (POST /api/sessions/{id}/rewind).
 */
export function rewindToMessage(messageId) {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  if (!sessionId || !messageId) return;
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 되감기할 수 없습니다.', 'warning');
    return;
  }
  if (isActionInFlight) {
    showToast('이전 작업이 진행 중입니다.', 'info', 2000);
    return;
  }

  const modal = createTopModal('rewind-confirm-modal');
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">대화 되감기</h3>
      <p style="margin-bottom: 0.75rem;">이 메시지와 이후의 모든 대화를 삭제하고 직전 턴 상태로 복원하시겠습니까?</p>
      <div class="form-actions">
        <button type="button" class="btn btn-danger" id="btn-confirm-rewind">되감기</button>
        <button type="button" class="btn" id="btn-cancel-rewind">취소</button>
      </div>
    </div>
  `;
  activateDialog(modal, { initialFocus: '#btn-cancel-rewind', label: '대화 되감기 확인' });
  document.getElementById('btn-cancel-rewind').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });
  document.getElementById('btn-confirm-rewind').addEventListener('click', async () => {
    if (isActionInFlight) return;
    isActionInFlight = true;
    const btn = document.getElementById('btn-confirm-rewind');
    btn.disabled = true;
    try {
      const res = await apiPost(`/sessions/${sessionId}/rewind`, {
        message_id: messageId,
        include_target: true,
      });
      closeDialog(modal, { remove: true });
      if (!isCurrentSession(sessionId, generation)) return;
      const sessionMod = await import('./chat_session.js');
      await sessionMod.reloadCurrentSessionMessages(sessionId);
      refreshDynamicState({ sessionId, generation, signal: getSessionSignal() });
      refreshSceneState({ sessionId, generation, signal: getSessionSignal() });
      showToast(`메시지 ${res.deleted_messages}건을 되감았습니다.`, 'success');
    } catch (err) {
      btn.disabled = false;
      showToast(`되감기 실패: ${err.message}`, 'error', 5000);
    } finally {
      isActionInFlight = false;
    }
  });
}

/**
 * 마지막 어시스턴트 턴을 롤백하고 동일 사용자 입력으로 재생성한다 (POST /api/sessions/{id}/messages/{msg_id}/regenerate).
 */
export async function regenerateMessage(messageId) {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  if (!sessionId || !messageId) return;
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 재생성할 수 없습니다.', 'warning');
    return;
  }
  if (isActionInFlight) {
    showToast('이전 작업이 진행 중입니다.', 'info', 2000);
    return;
  }
  if (!chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN) {
    showToast('채팅 연결이 끊어졌습니다. 다시 연결 후 재생성하세요.', 'warning', 4500);
    ensureReconnectButton(sessionId);
    return;
  }

  isActionInFlight = true;
  try {
    const res = await apiPost(`/sessions/${sessionId}/messages/${messageId}/regenerate`, {});
    if (!isCurrentSession(sessionId, generation)) return;
    const sessionMod = await import('./chat_session.js');
    await sessionMod.reloadCurrentSessionMessages(sessionId);
    refreshDynamicState({ sessionId, generation, signal: getSessionSignal() });
    refreshSceneState({ sessionId, generation, signal: getSessionSignal() });
    if (res.user_content) {
      const sent = sendTextToSession(res.user_content);
      if (!sent) {
        const input = document.getElementById('chat-input');
        if (input) input.value = res.user_content;
        showToast('WebSocket 연결이 끊어져 입력창에 원문을 복원했습니다. 다시 연결 후 전송하세요.', 'warning', 5000);
        ensureReconnectButton(sessionId);
      }
    }
  } catch (err) {
    showToast(`재생성 실패: ${err.message}`, 'error', 5000);
  } finally {
    isActionInFlight = false;
  }
}

/**
 * failed/partial 턴의 후처리 분석을 재실행한다 (POST /api/sessions/{id}/messages/{msg_id}/retry-analysis).
 */
export async function retryTurnAnalysis(messageId) {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  if (!sessionId || !messageId) return;
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 재분석할 수 없습니다.', 'warning');
    return;
  }
  if (isActionInFlight) {
    showToast('이전 작업이 진행 중입니다.', 'info', 2000);
    return;
  }
  isActionInFlight = true;
  showToast('턴 후처리 재분석을 실행합니다...', 'info', 2500);
  try {
    const res = await apiPost(`/sessions/${sessionId}/messages/${messageId}/retry-analysis`, {});
    if (!isCurrentSession(sessionId, generation)) return;
    const msgEl = document.querySelector(`.message[data-msg-id="${CSS.escape(messageId)}"]`);
    if (msgEl) {
      attachAssistantActions(msgEl, messageId, res.analysis_status || 'no_change');
    }
    refreshDynamicState({ sessionId, generation, signal: getSessionSignal() });
    refreshSceneState({ sessionId, generation, signal: getSessionSignal() });
    showToast(`재분석 완료 (${res.analysis_status})`, 'success');
  } catch (err) {
    showToast(`재분석 실패: ${err.message}`, 'error', 5000);
  } finally {
    isActionInFlight = false;
  }
}

/**
 * 현재 세션의 SceneState를 수동 편집한다 (PUT /api/sessions/{id}/scene-state).
 */
export function showSceneStateEditModal() {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  if (!sessionId || !lastSceneState) {
    showToast('편집할 장면 상태가 없습니다.', 'warning');
    return;
  }
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 장면 상태를 편집할 수 없습니다.', 'warning');
    return;
  }

  const modal = createTopModal('scene-edit-modal');
  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 620px; max-height: 85vh; overflow-y: auto;">
      <h3 class="card-title">장면 상태 수동 편집</h3>
      <form id="scene-edit-form">
        <div class="form-group"><label for="se-location">장소</label><input type="text" id="se-location" class="input" maxlength="200"></div>
        <div class="form-group"><label for="se-time">시간대</label><input type="text" id="se-time" class="input" maxlength="100"></div>
        <div class="form-group"><label for="se-summary">상황 요약</label><textarea id="se-summary" class="input" rows="3" maxlength="2000"></textarea></div>
        <div class="form-group"><label for="se-rolling-digest">장기 대화 요약 (Rolling Digest)</label><textarea id="se-rolling-digest" class="input" rows="3" maxlength="3000"></textarea></div>
        <div class="form-group"><label for="se-events">활성 이벤트 (줄바꿈 구분)</label><textarea id="se-events" class="input" rows="3"></textarea></div>
        <div class="form-group"><label for="se-facts">확정 사실 (줄바꿈 구분)</label><textarea id="se-facts" class="input" rows="3"></textarea></div>
        <div class="form-group"><label for="se-hooks">미해결 복선 (줄바꿈 구분)</label><textarea id="se-hooks" class="input" rows="3"></textarea></div>
        <div class="form-group"><label for="se-flags">장면 플래그 (JSON 객체)</label><textarea id="se-flags" class="input" rows="3"></textarea></div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-save-scene-edit">저장</button>
          <button type="button" class="btn" id="btn-cancel-scene-edit">취소</button>
        </div>
      </form>
    </div>
  `;

  document.getElementById('se-location').value = lastSceneState.location || '';
  document.getElementById('se-time').value = lastSceneState.time_label || '';
  document.getElementById('se-summary').value = lastSceneState.situation_summary || '';
  document.getElementById('se-rolling-digest').value = lastSceneState.rolling_digest || '';
  document.getElementById('se-events').value = (lastSceneState.active_events || []).join('\n');
  document.getElementById('se-facts').value = (lastSceneState.active_facts || []).join('\n');
  document.getElementById('se-hooks').value = (lastSceneState.unresolved_hooks || []).join('\n');
  document.getElementById('se-flags').value = JSON.stringify(lastSceneState.scene_flags || {}, null, 2);

  activateDialog(modal, { initialFocus: '#se-location', label: '장면 상태 편집' });
  document.getElementById('btn-cancel-scene-edit').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });

  document.getElementById('scene-edit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const parseLines = (id) => document.getElementById(id).value
      .split('\n').map(s => s.trim()).filter(Boolean);
    let sceneFlags = {};
    try {
      const parsed = JSON.parse(document.getElementById('se-flags').value.trim() || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('JSON 객체 형식이어야 합니다.');
      }
      sceneFlags = parsed;
    } catch (err) {
      showToast(`장면 플래그 JSON 오류: ${err.message}`, 'error', 5000);
      return;
    }

    const saveBtn = document.getElementById('btn-save-scene-edit');
    saveBtn.disabled = true;
    try {
      await apiPut(`/sessions/${sessionId}/scene-state`, {
        expected_revision: lastSceneState.revision,
        location: document.getElementById('se-location').value.trim(),
        time_label: document.getElementById('se-time').value.trim(),
        situation_summary: document.getElementById('se-summary').value.trim(),
        rolling_digest: document.getElementById('se-rolling-digest').value.trim(),
        active_events: parseLines('se-events'),
        active_facts: parseLines('se-facts'),
        unresolved_hooks: parseLines('se-hooks'),
        scene_flags: sceneFlags,
      });
      closeDialog(modal, { remove: true });
      if (!isCurrentSession(sessionId, generation)) return;
      showToast('장면 상태가 수정되었습니다.', 'success');
      refreshSceneState({ sessionId, generation, signal: getSessionSignal() });
    } catch (err) {
      saveBtn.disabled = false;
      showToast(`장면 상태 수정 실패: ${err.message}`, 'error', 5000);
    }
  });
}

/**
 * 캐릭터 DynamicState를 수동 편집한다 (PUT /api/sessions/{id}/dynamic-state/{character_id}).
 */
export function showDynamicStateEditModal(characterId) {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  const character = lastDynamicCharacters.get(characterId);
  if (!sessionId || !character) {
    showToast('편집할 캐릭터 상태가 없습니다.', 'warning');
    return;
  }
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 캐릭터 상태를 편집할 수 없습니다.', 'warning');
    return;
  }

  const axes = [
    ['trust', '신뢰'],
    ['familiarity', '친밀도'],
    ['emotional_reliance', '감정 의존'],
    ['comfort_with_silence', '침묵 편안함'],
    ['willingness_to_initiate', '다가감'],
    ['fear_of_rejection', '거절 공포'],
    ['boundary_sensitivity', '경계 민감'],
    ['repair_ability', '회복력'],
  ];

  const modal = createTopModal('dynamic-edit-modal');
  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 620px; max-height: 85vh; overflow-y: auto;">
      <h3 class="card-title">${escapeHtml(String(character.character_name))} 상태 편집</h3>
      <form id="dynamic-edit-form">
        <div class="form-group"><label for="de-emotion">현재 감정 상태</label><input type="text" id="de-emotion" class="input" maxlength="100"></div>
        <div class="form-group"><label for="de-defense">활성 방어전략</label><input type="text" id="de-defense" class="input" maxlength="100"></div>
        <div class="form-group">
          <label>관계 지표 (0 ~ 100)</label>
          <div id="de-axes" class="state-edit-grid"></div>
        </div>
        <div class="form-group"><label for="de-topic-comfort">주제별 편안함 (JSON 객체, 0~100)</label><textarea id="de-topic-comfort" class="input" rows="3"></textarea></div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-save-dynamic-edit">저장</button>
          <button type="button" class="btn" id="btn-cancel-dynamic-edit">취소</button>
        </div>
      </form>
    </div>
  `;

  document.getElementById('de-emotion').value = character.emotional_state || '';
  document.getElementById('de-defense').value = character.defense_strategy || '';
  document.getElementById('de-topic-comfort').value = JSON.stringify(character.topic_comfort || {}, null, 2);

  const axesContainer = document.getElementById('de-axes');
  const rel = character.relationship || {};
  for (const [key, labelText] of axes) {
    const wrap = document.createElement('label');
    wrap.className = 'state-edit-axis';
    const caption = document.createElement('span');
    caption.textContent = labelText;
    const input = document.createElement('input');
    input.type = 'number';
    input.className = 'input';
    input.min = '0';
    input.max = '100';
    input.dataset.axisKey = key;
    input.value = String(rel[key] ?? 0);
    wrap.append(caption, input);
    axesContainer.appendChild(wrap);
  }

  activateDialog(modal, { initialFocus: '#de-emotion', label: '캐릭터 동적 상태 편집' });
  document.getElementById('btn-cancel-dynamic-edit').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });

  document.getElementById('dynamic-edit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const relationshipState = {};
    axesContainer.querySelectorAll('input[data-axis-key]').forEach(input => {
      relationshipState[input.dataset.axisKey] = Number(input.value);
    });
    let topicComfort = {};
    try {
      const parsed = JSON.parse(document.getElementById('de-topic-comfort').value.trim() || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('JSON 객체 형식이어야 합니다.');
      }
      topicComfort = parsed;
    } catch (err) {
      showToast(`주제별 편안함 JSON 오류: ${err.message}`, 'error', 5000);
      return;
    }

    const saveBtn = document.getElementById('btn-save-dynamic-edit');
    saveBtn.disabled = true;
    try {
      await apiPut(`/sessions/${sessionId}/dynamic-state/${characterId}`, {
        expected_version: character.version,
        relationship_state: relationshipState,
        topic_comfort: topicComfort,
        current_emotional_state: document.getElementById('de-emotion').value.trim(),
        active_defense_strategy: document.getElementById('de-defense').value.trim() || null,
      });
      closeDialog(modal, { remove: true });
      if (!isCurrentSession(sessionId, generation)) return;
      showToast('캐릭터 상태가 수정되었습니다.', 'success');
      refreshDynamicState({ sessionId, generation, signal: getSessionSignal() });
    } catch (err) {
      saveBtn.disabled = false;
      showToast(`캐릭터 상태 수정 실패: ${err.message}`, 'error', 5000);
    }
  });
}

/**
 * 세션 상태를 초기화한다 (POST /api/sessions/{id}/state/reset).
 */
export function showResetStateModal(scope = 'all') {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  if (!sessionId) return;
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 상태를 초기화할 수 없습니다.', 'warning');
    return;
  }
  const scopeLabels = {
    all: '장면 상태와 모든 캐릭터 동적 상태',
    scene: '장면 상태(SceneState)',
    dynamic: '모든 캐릭터 동적 상태(DynamicState)',
  };
  const label = scopeLabels[scope] || scopeLabels.all;

  const modal = createTopModal('state-reset-modal');
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">상태 초기화</h3>
      <p style="margin-bottom: 0.75rem;"><strong>${escapeHtml(label)}</strong>을(를) 초기값으로 되돌리시겠습니까?</p>
      <div class="form-actions">
        <button type="button" class="btn btn-danger" id="btn-confirm-state-reset">초기화</button>
        <button type="button" class="btn" id="btn-cancel-state-reset">취소</button>
      </div>
    </div>
  `;
  activateDialog(modal, { initialFocus: '#btn-cancel-state-reset', label: '상태 초기화 확인' });
  document.getElementById('btn-cancel-state-reset').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });
  document.getElementById('btn-confirm-state-reset').addEventListener('click', async () => {
    const btn = document.getElementById('btn-confirm-state-reset');
    btn.disabled = true;
    try {
      await apiPost(`/sessions/${sessionId}/state/reset`, { scope });
      closeDialog(modal, { remove: true });
      if (!isCurrentSession(sessionId, generation)) return;
      showToast('상태가 초기화되었습니다.', 'success');
      refreshDynamicState({ sessionId, generation, signal: getSessionSignal() });
      refreshSceneState({ sessionId, generation, signal: getSessionSignal() });
    } catch (err) {
      btn.disabled = false;
      showToast(`상태 초기화 실패: ${err.message}`, 'error', 5000);
    }
  });
}
