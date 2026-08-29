// frontend/js/pages/chat_composer.js
// [v1.0.0] 채팅 메시지 전송 + 스트리밍 + Inspector 모듈 — DD-11 모듈 분리
//
// WebSocket 연결, 메시지 전송/수신, 동적 상태 갱신,
// 프롬프트 Inspector 렌더링을 담당한다.
// chat_session.js의 selectSession()에서 connectWebSocket()을 호출한다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';

import { getState, setState } from '../store.js';

import { enforceMessageDomLimit } from './chat_utils.js';

// WebSocket 인스턴스 — 모듈 스코프
// [v1.1.1] 스트리밍 상태 추적 — SC-09 Stop 버튼 제어
// [v1.0.0] 블록 종류별 색상 매핑 — 토큰 예산 바 세그먼트에 사용
// [v1.1.1] WebSocket 인스턴스 — 모듈 스코프 (전역 아님)
let chatWebSocket = null;
let websocketGeneration = 0;

export function disconnectWebSocket() {
  websocketGeneration += 1;
  if (chatWebSocket) {
    chatWebSocket.onmessage = null;
    chatWebSocket.onerror = null;
    chatWebSocket.close();
    chatWebSocket = null;
  }
  _restoreSendButton();
}

const BLOCK_COLORS = {
  system_base: '#6366f1',
  ai_persona: '#f472b6',
  user_persona: '#60a5fa',
  worldbook: '#34d399',
  lorebook_match: '#fbbf24',
  chat_history: '#a78bfa',
  current_input: '#fb923c',
};
const RELATIONSHIP_COLORS = [
  '#4ade80', '#60a5fa', '#f472b6', '#a78bfa',
  '#fbbf24', '#f87171', '#fb923c', '#34d399',
];

/**
 * WebSocket으로 채팅 서버에 연결한다.
 * 기존 연결이 있으면 닫고 새로 연결한다.
 */
export async function connectWebSocket(sessionId) {
  disconnectWebSocket();
  const generation = websocketGeneration;

  const issued = await apiPost(`/sessions/${sessionId}/ws-capability`, {});
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
  const wsUrl = `${scheme}://${window.location.host}/api/ws/chat/${sessionId}`;
  const socket = new WebSocket(wsUrl, ['chitchat', issued.capability]);
  chatWebSocket = socket;

  socket.onmessage = (event) => {
    if (generation !== websocketGeneration || socket !== chatWebSocket) return;
    const data = JSON.parse(event.data);
    const messagesEl = document.getElementById('chat-messages');
    if (!messagesEl) return;

    if (data.type === 'chunk') {
      // 스트리밍 청크 — AI 메시지에 추가
      let aiMsg = messagesEl.querySelector('.message-streaming');
      if (!aiMsg) {
        aiMsg = document.createElement('div');
        aiMsg.className = 'message message-assistant message-streaming';
        aiMsg.innerHTML = '<div class="message-role">🤖 AI</div><div class="message-content"></div>';
        messagesEl.appendChild(aiMsg);
        enforceMessageDomLimit(messagesEl);
      }
      aiMsg.querySelector('.message-content').textContent += data.content;
      messagesEl.scrollTop = messagesEl.scrollHeight;
    } else if (data.type === 'done') {
      // 스트리밍 완료 — 클래스 제거 + 프롬프트 버튼 추가
      const streamingMsg = messagesEl.querySelector('.message-streaming');
      if (streamingMsg) {
        streamingMsg.classList.remove('message-streaming');
        // [v1.0.0] done 메시지에 message_id가 포함되어 있으면 프롬프트 버튼 추가
        if (data.message_id) {
          streamingMsg.dataset.msgId = data.message_id;

          // 🔍 프롬프트 버튼
          const btn = document.createElement('button');
          btn.className = 'btn-show-prompt';
          btn.textContent = '🔍 프롬프트';
          // [v1.1.3] onclick 프로퍼티 할당 → addEventListener 전환
          btn.addEventListener('click', () => showPromptSnapshot(data.message_id));
          streamingMsg.appendChild(btn);

          // 🔍 턴 결과 버튼 [v1.2.0]
          const turnBtn = document.createElement('button');
          turnBtn.className = 'btn-show-turn-result';
          turnBtn.style.marginLeft = '0.5rem';
          turnBtn.textContent = '🔍 턴 결과';
          turnBtn.addEventListener('click', () => showTurnResult(data.message_id));
          streamingMsg.appendChild(turnBtn);

          const status = document.createElement('span');
          status.className = `turn-status turn-status-${String(data.turn_result_status || 'no_change')}`;
          status.textContent = data.turn_result_status === 'applied'
            ? '상태 적용됨'
            : data.turn_result_status === 'failed'
              ? '상태 분석 실패 · 응답 보존됨'
              : '상태 변화 없음';
          streamingMsg.appendChild(status);

          // 자동으로 Inspector에 최신 스냅샷 표시
          showPromptSnapshot(data.message_id);
        }
      }
      // 동적 상태 & 장면 상태 갱신
      refreshDynamicState();
      refreshSceneState();
      // [v1.1.1] 스트리밍 종료 — 버튼 복원
      _restoreSendButton();
    } else if (data.type === 'error') {
      // 스트리밍 에러 — 에러 메시지 표시
      const streamingMsg = messagesEl.querySelector('.message-streaming');
      if (streamingMsg) {
        streamingMsg.classList.remove('message-streaming');
        streamingMsg.classList.add('message-error');
        streamingMsg.querySelector('.message-content').textContent = `⚠️ ${data.content}`;
      } else {
        const errMsg = document.createElement('div');
        errMsg.className = 'message message-assistant message-error';
        errMsg.innerHTML = `<div class="message-role">⚠️ 오류</div><div class="message-content">${escapeHtml(data.content)}</div>`;
        messagesEl.appendChild(errMsg);
      }
      messagesEl.scrollTop = messagesEl.scrollHeight;
      // [v1.1.1] 스트리밍 에러 시에도 버튼 복원
      _restoreSendButton();
    }
  };

  socket.onopen = () => {
    document.getElementById('btn-ws-reconnect')?.remove();
  };

  socket.onclose = () => {
    if (generation !== websocketGeneration || socket !== chatWebSocket) return;
    _restoreSendButton();
    showToast('연결이 종료되었습니다. 다시 연결할 수 있습니다.', 'warning', 5000);
    const area = document.getElementById('chat-input-area');
    if (area && !document.getElementById('btn-ws-reconnect')) {
      const reconnect = document.createElement('button');
      reconnect.type = 'button'; reconnect.id = 'btn-ws-reconnect'; reconnect.className = 'btn';
      reconnect.textContent = '다시 연결';
      reconnect.addEventListener('click', () => connectWebSocket(sessionId));
      area.appendChild(reconnect);
    }
  };

  socket.onerror = () => {
    if (generation !== websocketGeneration || socket !== chatWebSocket) return;
    console.error('WebSocket 연결 오류');
    _restoreSendButton();
  };
}

/**
 * 메시지를 전송한다.
 * WebSocket이 열려있지 않으면 무시한다.
 */
export function sendMessage() {
  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  if (!text || !chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN) return;

  // 사용자 메시지 표시
  const messagesEl = document.getElementById('chat-messages');
  const emptyMsg = messagesEl.querySelector('.chat-empty');
  if (emptyMsg) emptyMsg.remove();

  const userMsg = document.createElement('div');
  userMsg.className = 'message message-user';
  userMsg.innerHTML = `<div class="message-role">👤 나</div><div class="message-content">${escapeHtml(text)}</div>`;
  messagesEl.appendChild(userMsg);
  enforceMessageDomLimit(messagesEl);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  // WebSocket으로 전송
  chatWebSocket.send(text);
  input.value = '';

  // [v1.1.1] 스트리밍 상태 — 버튼을 '⏹ 중지'로 변경
  setState('isStreaming', true);
  const sendBtn = document.getElementById('btn-send');
  if (sendBtn) {
    sendBtn.textContent = '⏹ 중지';
    sendBtn.classList.add('btn-stop');
  }
}

/**
 * [v1.1.1] 스트리밍 중지를 요청한다.
 * WebSocket으로 {type: "cancel"} 메시지를 전송하여 서버의 Task를 취소한다.
 */
export function stopStreaming() {
  if (!chatWebSocket || chatWebSocket.readyState !== WebSocket.OPEN) return;
  chatWebSocket.send(JSON.stringify({ type: 'cancel' }));
  _restoreSendButton();
}

/**
 * [v1.1.1] 전송 버튼을 원래 상태로 복원한다.
 */
function _restoreSendButton() {
  setState('isStreaming', false);
  const sendBtn = document.getElementById('btn-send');
  if (sendBtn) {
    sendBtn.textContent = '전송';
    sendBtn.classList.remove('btn-stop');
  }
}

/**
 * 현재 세션의 동적 상태를 새로고침한다.
 * store의 currentSessionId를 참조한다.
 */
export async function refreshDynamicState() {
  const currentSessionId = getState('currentSessionId');
  if (!currentSessionId) return;
  const body = document.getElementById('tab-state');
  if (!body) return;

  try {
    const state = await apiGet(`/sessions/${currentSessionId}/dynamic-state`);
    if (!state.exists) {
      body.innerHTML = '<p class="text-secondary">동적 상태가 아직 생성되지 않았습니다.</p>';
      return;
    }

    const characters = Array.isArray(state.characters) ? state.characters : [];
    let html = '';
    for (const character of characters) {
      const r = character.relationship;
      const bars = [
      { label: '신뢰', value: r.trust, color: '#4ade80' },
      { label: '친밀도', value: r.familiarity, color: '#60a5fa' },
      { label: '감정 의존', value: r.emotional_reliance, color: '#f472b6' },
      { label: '침묵 편안함', value: r.comfort_with_silence, color: '#a78bfa' },
      { label: '다가감', value: r.willingness_to_initiate, color: '#fbbf24' },
      { label: '거절 공포', value: r.fear_of_rejection, color: '#f87171' },
      { label: '경계 민감', value: r.boundary_sensitivity, color: '#fb923c' },
      { label: '회복력', value: r.repair_ability, color: '#34d399' },
    ];

      html += `
      <section class="character-state">
      <h5>${escapeHtml(String(character.character_name))}</h5>
      <div class="state-meta">
        <span class="badge">턴 ${character.turn_count}</span>
        <span class="badge">${escapeHtml(String(character.emotional_state))}</span>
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

    // 기억 목록
    if (character.memories.length > 0) {
      html += '<div class="state-section"><h5>📝 기억</h5>';
      for (const m of character.memories) {
        html += `<div class="memory-item"><span class="memory-trigger">[${escapeHtml(String(m.trigger))}]</span> ${escapeHtml(m.content)}</div>`;
      }
      html += '</div>';
    }
      html += '</section>';
    }

    body.innerHTML = html;
    body.querySelectorAll('.character-state').forEach((section, characterIndex) => {
      const character = characters[characterIndex];
      section.ariaLabel = `${String(character.character_name)} 상태`;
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
    showToast('동적 상태 로드 실패', 'error', 3000);
    body.innerHTML = '<p class="text-secondary">동적 상태를 불러올 수 없습니다</p>';
  }
}

/**
 * [v1.0.0] 프롬프트 스냅샷을 Inspector 탭에 표시한다.
 * designs.md §9.9 프롬프트 Inspector 규격 준수.
 */
export async function showPromptSnapshot(messageId) {
  // [v1.1.2] currentSessionId 참조 에러 수정: store에서 현재 세션 ID를 가져오고 없을 시 예외 처리
  const currentSessionId = getState('currentSessionId');
  if (!currentSessionId) {
    showToast('선택된 세션이 없습니다.', 'error', 3000);
    return;
  }

  // Inspector 탭으로 전환
  document.querySelectorAll('.panel-tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.panel-tab-body').forEach(b => b.classList.remove('active'));
  document.querySelector('[data-tab="inspector"]')?.classList.add('active');
  document.getElementById('tab-inspector')?.classList.add('active');

  // 패널이 접혀있으면 펼침
  const panel = document.getElementById('dynamic-state-panel');
  if (panel?.classList.contains('collapsed')) {
    panel.classList.remove('collapsed');
    const btn = document.getElementById('btn-toggle-panel');
    if (btn) btn.textContent = '◀';
  }

  const inspectorBody = document.getElementById('tab-inspector');
  if (!inspectorBody) return;

  inspectorBody.innerHTML = '<p class="text-secondary" style="text-align:center;">스냅샷 로딩 중...</p>';

  try {
    const snapshot = await apiGet(`/sessions/${currentSessionId}/messages/${messageId}/snapshot`);
    inspectorBody.innerHTML = renderInspectorContent(snapshot);
    bindInspectorAttributes(inspectorBody, snapshot);
  } catch (err) {
    inspectorBody.innerHTML = `
      <div class="inspector-empty">
        <div class="inspector-empty-icon">⚠️</div>
        <p>스냅샷 로드 실패<br><small>${escapeHtml(err.message)}</small></p>
      </div>
    `;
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
  html += '<div class="inspector-section"><div class="inspector-section-title">📋 블록 구성</div>';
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
    html += `<div class="inspector-section"><div class="inspector-section-title">📖 로어 매칭 (${loreIds.length}건)</div>`;
    html += '<div class="id-chip-list">';
    for (const id of loreIds) {
      html += `<span class="id-chip lore">${escapeHtml(id)}</span>`;
    }
    html += '</div></div>';
  }

  // ④ 잘린 히스토리
  if (truncIds.length > 0) {
    html += `<div class="inspector-section"><div class="inspector-section-title">✂️ 잘린 히스토리 (${truncIds.length}건)</div>`;
    html += '<div class="id-chip-list">';
    for (const id of truncIds) {
      html += `<span class="id-chip truncated">${escapeHtml(id)}</span>`;
    }
    html += '</div></div>';
  }

  const providerMessages = snapshot.provider_messages || [];
  if (providerMessages.length > 0) {
    html += `<div class="inspector-section"><div class="inspector-section-title">📨 실제 Provider payload (${Number(snapshot.provider_payload_bytes || 0)} bytes)</div>`;
    for (const message of providerMessages) {
      html += `<pre class="prompt-payload">[${escapeHtml(String(message.role))}]\n${escapeHtml(String(message.content))}</pre>`;
    }
    html += '</div>';
  }

  // ⑤ 메타 정보
  html += `
    <div class="inspector-section">
      <div class="inspector-section-title">ℹ️ 메타</div>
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
    : (usage >= 80 ? '#f59e0b' : 'var(--text-primary)');
  const usageElement = container.querySelector('.token-budget-usage');
  if (usageElement) usageElement.style.color = usageColor;

  const blocks = budgetTokens > 0 ? (snapshot.blocks || []) : [];
  container.querySelectorAll('.token-segment').forEach((segment, index) => {
    const block = blocks[index];
    const color = BLOCK_COLORS[block.kind] || '#94a3b8';
    const percent = Math.max(0, Math.min(100, Number(block.token_estimate) / budgetTokens * 100));
    segment.style.width = `${percent}%`;
    segment.style.background = color;
    segment.title = `${String(block.kind)}: ${Number(block.token_estimate)}`;
  });
  const uniqueKinds = [...new Set(blocks.map(block => block.kind))];
  container.querySelectorAll('.legend-dot').forEach((dot, index) => {
    dot.style.background = BLOCK_COLORS[uniqueKinds[index]] || '#94a3b8';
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
export async function refreshSceneState() {
  const currentSessionId = getState('currentSessionId');
  if (!currentSessionId) return;
  const body = document.getElementById('tab-scene');
  if (!body) return;

  try {
    const state = await apiGet(`/sessions/${currentSessionId}/scene-state`);

    let html = `
      <div class="state-meta">
        <span class="badge">Revision ${state.revision}</span>
        <span class="badge">Turn ${state.updated_turn}</span>
      </div>
      <div class="scene-details" style="font-size: 0.9rem; display: flex; flex-direction: column; gap: 0.5rem; margin-top: 0.8rem;">
        <div><strong>📍 장소:</strong> <span>${escapeHtml(state.location || '미정')}</span></div>
        <div><strong>🕒 시간대:</strong> <span>${escapeHtml(state.time_label || '미정')}</span></div>
        <div><strong>👥 등장인물:</strong> <span>${escapeHtml(state.present_character_ids.map(id => state.character_names?.[id] || id).join(', ') || '없음')}</span></div>
        <div><strong>📝 상황 요약:</strong> <p style="margin: 0.2rem 0; font-size: 0.85rem; line-height: 1.4;">${escapeHtml(state.situation_summary || '요약 없음')}</p></div>
      </div>
    `;

    // 활성 이벤트
    if (state.active_events.length > 0) {
      html += '<div class="state-section" style="margin-top: 0.8rem;"><h5>⚡ 활성 이벤트</h5>';
      for (const e of state.active_events) {
        html += `<div class="event-item" style="font-size: 0.85rem; margin-top: 0.2rem;">• ${escapeHtml(e)}</div>`;
      }
      html += '</div>';
    }
    if (state.active_facts.length > 0) {
      html += '<div class="state-section"><h5>📌 확정 사실</h5>';
      for (const fact of state.active_facts) html += `<div>• ${escapeHtml(fact)}</div>`;
      html += '</div>';
    }
    if (state.unresolved_hooks.length > 0) {
      html += '<div class="state-section"><h5>🧭 미해결 훅</h5>';
      for (const hook of state.unresolved_hooks) html += `<div>• ${escapeHtml(hook)}</div>`;
      html += '</div>';
    }

    // 장면 플래그
    const flagKeys = Object.keys(state.scene_flags);
    if (flagKeys.length > 0) {
      html += '<div class="state-section" style="margin-top: 0.8rem;"><h5>🚩 장면 플래그</h5>';
      for (const k of flagKeys) {
        html += `<div class="flag-item" style="font-size: 0.85rem; margin-top: 0.2rem;"><strong>${escapeHtml(k)}:</strong> ${escapeHtml(String(state.scene_flags[k]))}</div>`;
      }
      html += '</div>';
    }

    body.innerHTML = html;
  } catch (err) {
    body.innerHTML = '<p class="text-secondary">장면 상태를 불러올 수 없습니다 (초기화 대기 중).</p>';
  }
}

/**
 * 턴 후처리 결과(TurnResult)를 팝업 모달창으로 표시한다. [v1.2.0]
 */
export async function showTurnResult(messageId) {
  let modal = document.getElementById('turn-result-modal');
  if (modal) closeDialog(modal, { remove: true, restore: false });
  modal = document.createElement('div');
  modal.id = 'turn-result-modal';
  modal.className = 'modal';
  modal.style.cssText = 'display:flex; position:fixed; top:0; left:0; right:0; bottom:0; background:rgba(0,0,0,0.6); z-index:9999; justify-content:center; align-items:center;';
  document.body.appendChild(modal);

  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 600px; width: 90%; max-height: 80vh; overflow-y: auto; background: var(--bg-card); color: var(--text-primary); padding: 1.5rem; border-radius: 8px;">
      <h3 class="card-title" id="turn-result-title" style="margin-top: 0;">🔍 턴 분석 결과</h3>
      <div id="turn-result-content">
        <p style="text-align: center; color: var(--text-secondary);">로딩 중...</p>
      </div>
      <div class="form-actions" style="margin-top: 1.2rem; display: flex; justify-content: flex-end;">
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

  try {
    const res = await apiGet(`/messages/${messageId}/turn-result`);

    let patchHtml = '<em>없음</em>';
    if (res.scene_patch) {
      const p = res.scene_patch;
      patchHtml = `
        <div class="patch-details" style="font-size: 0.85rem; padding: 0.5rem; background: rgba(0,0,0,0.2); border-radius: 4px; display: flex; flex-direction: column; gap: 0.2rem;">
          <div><strong>예상 Revision:</strong> ${p.expected_revision}</div>
          ${p.location ? `<div><strong>📍 장소 변경:</strong> ${escapeHtml(p.location)}</div>` : ''}
          ${p.time_label ? `<div><strong>🕒 시간대 변경:</strong> ${escapeHtml(p.time_label)}</div>` : ''}
          ${p.situation_summary ? `<div><strong>상황 요약 변경:</strong> ${escapeHtml(p.situation_summary)}</div>` : ''}
          ${p.characters_entered.length ? `<div><strong>📥 인물 입장:</strong> ${escapeHtml(p.characters_entered.join(', '))}</div>` : ''}
          ${p.characters_left.length ? `<div><strong>📤 인물 퇴장:</strong> ${escapeHtml(p.characters_left.join(', '))}</div>` : ''}
          ${p.events_added.length ? `<div><strong>➕ 이벤트 추가:</strong> ${escapeHtml(p.events_added.join(', '))}</div>` : ''}
          ${p.events_resolved.length ? `<div><strong>➖ 이벤트 해결:</strong> ${escapeHtml(p.events_resolved.join(', '))}</div>` : ''}
          ${Object.keys(p.flags_set).length ? `<div><strong>🚩 플래그 설정:</strong> ${escapeHtml(JSON.stringify(p.flags_set))}</div>` : ''}
          ${p.flags_removed.length ? `<div><strong>🗑️ 플래그 제거:</strong> ${escapeHtml(p.flags_removed.join(', '))}</div>` : ''}
        </div>
      `;
    }

    const contentEl = document.getElementById('turn-result-content');
    contentEl.innerHTML = `
      <div style="display: flex; gap: 0.5rem; margin-bottom: 0.8rem; font-size: 0.8rem;">
        <span class="badge" style="background: var(--bg-sidebar); padding: 0.2rem 0.5rem; border-radius: 4px;">Turn ${res.turn_number}</span>
        <span class="badge" style="background: var(--bg-sidebar); padding: 0.2rem 0.5rem; border-radius: 4px;">Status: ${escapeHtml(String(res.analysis_status))}</span>
        <span class="badge" style="background: var(--bg-sidebar); padding: 0.2rem 0.5rem; border-radius: 4px;">Outcome: ${escapeHtml(String(res.outcome))}</span>
      </div>
      ${res.analysis_status === 'failed' ? `<p role="status" class="text-secondary">응답은 보존됐고 상태는 적용되지 않았습니다. ${escapeHtml(res.analysis_error || '')}</p>` : ''}

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>📝 턴 요약:</strong>
        <p style="margin: 0.2rem 0; font-size: 0.9rem; line-height: 1.4;">${escapeHtml(res.summary)}</p>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>👤 플레이어 확정 행동 (Commitments):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.4;">
          ${res.player_commitments.map(c => `<li>${escapeHtml(c)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>🤖 NPC 행동:</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.4;">
          ${res.npc_actions.map(a => `<li>${escapeHtml(a)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>🌍 확정된 사실 (Established Facts):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.4;">
          ${res.established_facts.map(f => `<li>${escapeHtml(f)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>🔗 해결되지 않은 복선 (Unresolved Hooks):</strong>
        <ul style="margin: 0.2rem 0; padding-left: 1.2rem; font-size: 0.9rem; line-height: 1.4;">
          ${res.unresolved_hooks.map(h => `<li>${escapeHtml(h)}</li>`).join('') || '<li>없음</li>'}
        </ul>
      </div>

      <div class="info-section" style="margin-bottom: 0.8rem;">
        <strong>🎬 적용된 장면 패치 (Scene Patch):</strong>
        <div style="margin-top: 0.2rem;">${patchHtml}</div>
      </div>

      ${res.analysis_error ? `
        <div class="info-section" style="margin-bottom: 0.8rem; color: var(--accent-danger);">
          <strong>⚠️ 분석 오류:</strong>
          <pre style="margin: 0.2rem 0; font-size: 0.8rem; white-space: pre-wrap; font-family: monospace;">${escapeHtml(res.analysis_error)}</pre>
        </div>
      ` : ''}
    `;

  } catch (err) {
    document.getElementById('turn-result-content').innerHTML = `
      <p style="text-align: center; color: var(--accent-danger);">결과 로드 실패: ${escapeHtml(err.message)}</p>
    `;
  }
}
