// frontend/js/pages/chat_session.js
// [v1.1.1] 채팅 세션 관리 모듈 — ES6 모듈 전환
//
// 세션 목록 로드, 세션 선택, 세션 생성 모달을 담당한다.
// chat.js(오케스트레이터)에서 호출하며, chat_composer.js의 connectWebSocket을 사용한다.
// [v1.1.1] 전역 변수 제거 → store.js로 상태 관리 이전

import { apiGet, apiPost, apiPut, apiPatch, apiDelete, escapeHtml, showToast } from '../api.js';
import { getState, setState } from '../store.js';
import { activateDialog, closeDialog } from '../dialog.js';
import {
  MAX_RENDERED_MESSAGES,
  beginSessionScope,
  bindMessageBubble,
  enforceMessageDomLimit,
  getSessionGeneration,
  getSessionSignal,
  invalidateSessionScope,
  isCurrentSession,
  renderMessageBubble,
  renderedMessageIds,
  syncRegenerateButtons,
} from './chat_utils.js'; // 사용 및 re-export 겸용

// [v1.1.1] 순환 import 방지: chat_composer.js는 동적 import로 가져온다
let _composerMod = null;
let loadedMessageCount = 0;
let nextBefore = null;
let historyLoading = false;
let currentSessionMeta = null;

function updateSessionToolbar(meta, summaryText = '') {
  const titleEl = document.getElementById('chat-session-title');
  const summaryEl = document.getElementById('chat-session-summary');
  const switchBtn = document.getElementById('btn-switch-profile');
  if (!meta) {
    if (titleEl) titleEl.textContent = '세션을 선택하세요';
    if (summaryEl) summaryEl.textContent = '';
    if (switchBtn) switchBtn.style.display = 'none';
    return;
  }
  if (titleEl) titleEl.textContent = meta.title || '세션';
  if (summaryEl && summaryText !== null) summaryEl.textContent = summaryText;
  if (switchBtn) switchBtn.style.display = 'inline-flex';
}

/**
 * #settings-panel 닫힘 시 활성 세션 헤더의 프로필/캐릭터 요약을 비파괴 갱신한다.
 * WS 연결과 스크롤 상태는 전혀 건드리지 않는다.
 */
export async function refreshActiveSessionHeader() {
  const sessionId = getState('currentSessionId');
  if (!sessionId || !currentSessionMeta || currentSessionMeta.id !== sessionId) return;
  try {
    const profiles = await apiGet('/chat-profiles');
    if (getState('currentSessionId') !== sessionId) return;
    const matched = profiles.find(p => p.id === currentSessionMeta.chat_profile_id);
    const summary = matched ? `${matched.name} · AI ${matched.ai_persona_ids.length}명` : '';
    updateSessionToolbar(currentSessionMeta, summary);
  } catch { /* 비파괴 갱신 실패 시 기존 헤더 유지 */ }
}
async function getComposerModule() {
  if (!_composerMod) {
    _composerMod = await import('./chat_composer.js');
  }
  return _composerMod;
}

/**
 * 세션 목록을 API에서 가져와 #session-list에 렌더링한다.
 * [v1.1.1] onclick 인라인 → data-session-id + 이벤트 위임으로 전환
 */
export async function loadSessions({ signal } = {}) {
  const listEl = document.getElementById('session-list');
  if (!listEl) return;

  if (!listEl.dataset.delegatedBound) {
    listEl.dataset.delegatedBound = '1';
    listEl.addEventListener('click', (e) => {
      const delBtn = e.target.closest('[data-action="deleteSession"]');
      if (delBtn) {
        e.stopPropagation();
        showDeleteSessionModal(delBtn.dataset.sessionId, delBtn.dataset.sessionTitle || '');
        return;
      }
      const item = e.target.closest('.session-item[data-session-id]');
      if (item) {
        selectSession(item.dataset.sessionId);
      }
    });
  }

  try {
    const sessions = await apiGet('/sessions', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    if (sessions.length === 0) {
      listEl.innerHTML = `<p class="session-empty">세션이 없습니다</p>`;
      return;
    }
    const currentId = getState('currentSessionId');
    listEl.innerHTML = sessions.map(s => `
      <div class="session-row">
        <button type="button" class="session-item">
          <div class="session-title">${escapeHtml(s.title)}</div>
          <div class="session-status">${escapeHtml(s.status)}</div>
        </button>
        <button type="button" class="btn btn-sm btn-danger session-delete-btn" data-action="deleteSession" aria-label="세션 삭제" title="세션 삭제">삭제</button>
      </div>
    `).join('');
    listEl.querySelectorAll('.session-row').forEach((row, index) => {
      const session = sessions[index];
      const item = row.querySelector('.session-item');
      const delBtn = row.querySelector('[data-action="deleteSession"]');
      const active = session.id === currentId;
      item.dataset.sessionId = session.id;
      item.ariaPressed = String(active);
      item.classList.toggle('active', active);
      delBtn.dataset.sessionId = session.id;
      delBtn.dataset.sessionTitle = session.title;
    });
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted) return;
    showToast(`세션 목록 로딩 실패: ${err.message}`, 'error', 5000);
    if (listEl.isConnected) {
      listEl.innerHTML = `<p class="session-empty">세션을 불러올 수 없습니다</p>`;
    }
  }
}

/**
 * 세션 삭제 확인 모달을 표시하고 확인 시 DELETE /api/sessions/{id}를 호출한다.
 */
function showDeleteSessionModal(sessionId, sessionTitle) {
  let modal = document.getElementById('session-delete-modal');
  if (modal) closeDialog(modal, { remove: true, restore: false });
  modal = document.createElement('div');
  modal.id = 'session-delete-modal';
  modal.className = 'modal';
  modal.style.cssText = '';
  document.body.appendChild(modal);

  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">세션 삭제</h3>
      <p style="margin-bottom: 0.75rem;">
        <strong>${escapeHtml(sessionTitle || sessionId)}</strong> 세션을 삭제하시겠습니까?
      </p>
      <p class="text-secondary" style="font-size: 0.85rem; margin-bottom: 1rem;">
        세션과 연결된 모든 대화 기록, 장면 상태, 동적 상태가 영구 삭제됩니다.
      </p>
      <div class="form-actions">
        <button type="button" class="btn btn-danger" id="btn-confirm-delete-session">삭제</button>
        <button type="button" class="btn" id="btn-cancel-delete-session">취소</button>
      </div>
    </div>
  `;

  activateDialog(modal, { initialFocus: '#btn-cancel-delete-session', label: '세션 삭제 확인' });

  document.getElementById('btn-cancel-delete-session').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });

  document.getElementById('btn-confirm-delete-session').addEventListener('click', async () => {
    const confirmBtn = document.getElementById('btn-confirm-delete-session');
    confirmBtn.disabled = true;
    try {
      await apiDelete(`/sessions/${sessionId}`);
      if (getState('currentSessionId') === sessionId) {
        invalidateSessionScope();
        if (_composerMod) {
          _composerMod.disconnectWebSocket();
          _composerMod.resetSessionComposerCaches();
        }
        setState('currentSessionId', null);
        currentSessionMeta = null;
        updateSessionToolbar(null);
        loadedMessageCount = 0;
        nextBefore = null;
        historyLoading = false;
        renderedMessageIds.clear();
        const inputArea = document.getElementById('chat-input-area');
        if (inputArea) inputArea.style.display = 'none';
        const messagesEl = document.getElementById('chat-messages');
        if (messagesEl) {
          messagesEl.innerHTML = '<div class="chat-empty"><p>세션을 선택하거나 새로 생성하세요.</p></div>';
        }
        const tabState = document.getElementById('tab-state');
        if (tabState) tabState.innerHTML = '<p class="text-secondary">세션을 선택하면 캐릭터 동적 상태가 표시됩니다.</p>';
        const tabScene = document.getElementById('tab-scene');
        if (tabScene) tabScene.innerHTML = '<p class="text-secondary">세션을 선택하면 장면 상태가 표시됩니다.</p>';
        const tabInspector = document.getElementById('tab-inspector');
        if (tabInspector) {
          tabInspector.innerHTML = '<div class="inspector-empty"><p>AI 메시지의 [프롬프트] 버튼을 클릭하면<br>조립 결과가 표시됩니다.</p></div>';
        }
      }
      closeDialog(modal, { remove: true });
      showToast('세션이 삭제되었습니다.', 'success');
      await loadSessions();
    } catch (err) {
      confirmBtn.disabled = false;
      showToast(`세션 삭제 실패: ${err.message}`, 'error', 5000);
    }
  });
}

/**
 * 세션을 선택하여 메시지를 로드하고 WebSocket을 연결한다.
 * Invariant (FD-07/CRIT-08): sessionGeneration + AbortSignal + currentSessionId 가드로
 * 빠른 세션 전환 시 크로스-세션 오염과 WS 누수를 차단한다.
 */
export async function selectSession(sessionId) {
  const { generation, signal } = beginSessionScope();
  if (_composerMod) {
    _composerMod.disconnectWebSocket();
    _composerMod.resetSessionComposerCaches();
  }
  setState('currentSessionId', sessionId);

  // R2-M07: <1024px 모바일 드로어에서 세션 선택 시 레일 자동 닫힘 + aria-expanded 동기화
  if (window.matchMedia('(max-width: 1023px)').matches) {
    const rail = document.getElementById('session-rail');
    if (rail?.classList.contains('mobile-open')) {
      rail.classList.remove('mobile-open');
      const railBtn = document.getElementById('btn-stage-rail-toggle');
      if (railBtn) railBtn.ariaExpanded = 'false';
    }
  }

  loadedMessageCount = 0;
  nextBefore = null;
  historyLoading = false;
  renderedMessageIds.clear();

  const inputArea = document.getElementById('chat-input-area');
  if (inputArea) inputArea.style.display = 'flex';

  document.querySelectorAll('#session-list .session-item').forEach(item => {
    const active = item.dataset.sessionId === sessionId;
    item.ariaPressed = String(active);
    item.classList.toggle('active', active);
  });

  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return;
  messagesEl.innerHTML = '<p style="color: var(--text-secondary); text-align: center;">메시지 로딩 중...</p>';

  try {
    const session = await apiGet(`/sessions/${sessionId}?limit=50`, { signal });
    if (signal.aborted || !isCurrentSession(sessionId, generation) || !messagesEl.isConnected) return;
    currentSessionMeta = {
      id: session.id,
      title: session.title,
      status: session.status,
      chat_profile_id: session.chat_profile_id || '',
      user_persona_id: session.user_persona_id || '',
    };
    updateSessionToolbar(currentSessionMeta);
    refreshActiveSessionHeader().catch(() => {});
    loadedMessageCount = session.messages?.length || 0;
    renderedMessageIds.clear();
    for (const message of session.messages || []) renderedMessageIds.add(message.id);
    nextBefore = session.next_before;
    if (session.messages && session.messages.length > 0) {
      messagesEl.innerHTML = historyPageHtml(session.messages, session.has_more);
      [...messagesEl.querySelectorAll('.message')].forEach((element, index) => {
        bindMessageBubble(element, session.messages[index]);
      });
      syncRegenerateButtons(messagesEl);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    } else {
      messagesEl.innerHTML = '<div class="chat-empty"><p>아직 메시지가 없습니다. 대화를 시작하세요!</p></div>';
    }
  } catch (err) {
    if (err.name === 'AbortError' || signal.aborted || !isCurrentSession(sessionId, generation)) return;
    showToast(`세션 로드 실패: ${err.message}`, 'error', 5000);
    if (messagesEl.isConnected) {
      messagesEl.innerHTML = '<div class="chat-empty"><p>세션을 불러올 수 없습니다</p></div>';
    }
  }

  if (signal.aborted || !isCurrentSession(sessionId, generation)) return;

  // WebSocket 연결 (chat_composer.js — 동적 import로 순환 방지)
  const composer = await getComposerModule();
  if (signal.aborted || !isCurrentSession(sessionId, generation)) return;
  await composer.connectWebSocket(sessionId, { generation, signal });
  if (signal.aborted || !isCurrentSession(sessionId, generation)) return;

  // 동적 상태 및 장면 상태 새로고침 [v1.2.0]
  composer.refreshDynamicState({ sessionId, generation, signal });
  composer.refreshSceneState({ sessionId, generation, signal });

  // 세션 목록 갱신 (활성 표시)
  await loadSessions({ signal });
}

function historyPageHtml(messages, hasMore) {
  const button = hasMore && loadedMessageCount < MAX_RENDERED_MESSAGES
    ? '<button class="btn btn-sm" id="btn-load-older">이전 메시지 불러오기</button>'
    : '';
  return `${button}${messages.map(m => renderMessageBubble(m)).join('')}`;
}

/**
 * 활성 세션의 메시지 목록만 WS를 끊지 않고 재조회한다 (되감기/재생성 후 동기화).
 */
export async function reloadCurrentSessionMessages(sessionId = getState('currentSessionId')) {
  const generation = getSessionGeneration();
  const signal = getSessionSignal();
  if (!sessionId || !isCurrentSession(sessionId, generation)) return false;
  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return false;
  try {
    const session = await apiGet(`/sessions/${sessionId}?limit=50`, { signal });
    if (signal?.aborted || !isCurrentSession(sessionId, generation) || !messagesEl.isConnected) return false;
    currentSessionMeta = {
      id: session.id,
      title: session.title,
      status: session.status,
      chat_profile_id: session.chat_profile_id || '',
      user_persona_id: session.user_persona_id || '',
    };
    updateSessionToolbar(currentSessionMeta);
    refreshActiveSessionHeader().catch(() => {});
    loadedMessageCount = session.messages?.length || 0;
    renderedMessageIds.clear();
    for (const message of session.messages || []) renderedMessageIds.add(message.id);
    nextBefore = session.next_before;
    if (session.messages && session.messages.length > 0) {
      messagesEl.innerHTML = historyPageHtml(session.messages, session.has_more);
      [...messagesEl.querySelectorAll('.message')].forEach((element, index) => {
        bindMessageBubble(element, session.messages[index]);
      });
      syncRegenerateButtons(messagesEl);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    } else {
      messagesEl.innerHTML = '<div class="chat-empty"><p>아직 메시지가 없습니다. 대화를 시작하세요!</p></div>';
    }
    return true;
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !isCurrentSession(sessionId, generation)) return false;
    showToast(`메시지 새로고침 실패: ${err.message}`, 'error', 5000);
    return false;
  }
}

/**
 * 활성 세션의 ChatProfile을 중도 전환하는 모달을 표시한다 (FD-10).
 */
export async function showSwitchProfileModal() {
  const sessionId = getState('currentSessionId');
  if (!sessionId) {
    showToast('선택된 세션이 없습니다.', 'warning');
    return;
  }
  if (getState('isStreaming')) {
    showToast('응답 생성 중에는 프로필을 변경할 수 없습니다.', 'warning');
    return;
  }

  let modal = document.getElementById('session-profile-modal');
  if (modal) closeDialog(modal, { remove: true, restore: false });
  modal = document.createElement('div');
  modal.id = 'session-profile-modal';
  modal.className = 'modal';
  modal.style.cssText = '';
  document.body.appendChild(modal);

  let profiles = [];
  try {
    profiles = await apiGet('/chat-profiles');
  } catch (err) {
    closeDialog(modal, { remove: true });
    showToast(`채팅 프로필 로드 실패: ${err.message}`, 'error', 5000);
    return;
  }

  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">채팅 프로필 전환</h3>
      <p class="text-secondary" style="font-size: 0.85rem; margin-bottom: 1rem;">
        새 프로필로 전환하면 추가된 AI 페르소나의 동적 상태가 초기 심리값으로 자동 초기화됩니다.
      </p>
      <form id="switch-profile-form">
        <div class="form-group">
          <label for="sp-chat-profile">채팅 프로필</label>
          <select id="sp-chat-profile" class="input" required></select>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-confirm-switch-profile">적용</button>
          <button type="button" class="btn" id="btn-cancel-switch-profile">취소</button>
        </div>
      </form>
    </div>
  `;

  const selectEl = document.getElementById('sp-chat-profile');
  for (const profile of profiles) {
    const opt = document.createElement('option');
    opt.value = profile.id;
    opt.textContent = profile.name;
    selectEl.appendChild(opt);
  }
  if (currentSessionMeta?.chat_profile_id) {
    selectEl.value = currentSessionMeta.chat_profile_id;
  }

  activateDialog(modal, { initialFocus: '#sp-chat-profile', label: '채팅 프로필 전환' });
  document.getElementById('btn-cancel-switch-profile').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });

  document.getElementById('switch-profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const chatProfileId = selectEl.value;
    if (!chatProfileId) return;
    const submitBtn = document.getElementById('btn-confirm-switch-profile');
    submitBtn.disabled = true;
    try {
      const updated = await apiPatch(`/sessions/${sessionId}/profile`, {
        chat_profile_id: chatProfileId,
      });
      if (currentSessionMeta && currentSessionMeta.id === sessionId) {
        currentSessionMeta.chat_profile_id = updated.chat_profile_id;
      }
      refreshActiveSessionHeader().catch(() => {});
      closeDialog(modal, { remove: true });
      showToast('채팅 프로필이 전환되었습니다.', 'success');
      const composer = await getComposerModule();
      composer.refreshDynamicState({ sessionId, generation: getSessionGeneration(), signal: getSessionSignal() });
      composer.refreshSceneState({ sessionId, generation: getSessionGeneration(), signal: getSessionSignal() });
    } catch (err) {
      submitBtn.disabled = false;
      showToast(`프로필 전환 실패: ${err.message}`, 'error', 5000);
    }
  });
}

export async function loadOlderMessages() {
  const sessionId = getState('currentSessionId');
  const generation = getSessionGeneration();
  const signal = getSessionSignal();
  if (!sessionId || !nextBefore || historyLoading || loadedMessageCount >= MAX_RENDERED_MESSAGES) return;
  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return;
  const remainingSlots = MAX_RENDERED_MESSAGES - messagesEl.querySelectorAll('.message').length;
  if (remainingSlots <= 0) return;
  const pageLimit = Math.min(50, remainingSlots);
  try {
    historyLoading = true;
    const page = await apiGet(
      `/sessions/${sessionId}?limit=${pageLimit}&before=${encodeURIComponent(nextBefore)}`,
      { signal },
    );
    if (signal?.aborted || !isCurrentSession(sessionId, generation) || !messagesEl.isConnected) return;
    document.getElementById('btn-load-older')?.remove();
    const uniqueMessages = (page.messages || []).filter(message => {
      if (renderedMessageIds.has(message.id)) return false;
      renderedMessageIds.add(message.id);
      return true;
    });
    loadedMessageCount += uniqueMessages.length;
    nextBefore = page.next_before;
    const canLoadMore = page.has_more && loadedMessageCount < MAX_RENDERED_MESSAGES;
    messagesEl.insertAdjacentHTML(
      'afterbegin', historyPageHtml(uniqueMessages, canLoadMore),
    );
    [...messagesEl.querySelectorAll('.message')]
      .slice(0, uniqueMessages.length)
      .forEach((element, index) => bindMessageBubble(element, uniqueMessages[index]));
    enforceMessageDomLimit(messagesEl);
    syncRegenerateButtons(messagesEl);
    loadedMessageCount = messagesEl.querySelectorAll('.message').length;
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !isCurrentSession(sessionId, generation)) return;
    showToast(`이전 메시지 로드 실패: ${err.message}`, 'error', 5000);
  } finally {
    if (generation === getSessionGeneration()) historyLoading = false;
  }
}

/**
 * [v1.0.0] 메시지 버블 HTML을 생성한다.
 * assistant 메시지에는 프롬프트 보기 버튼을 추가한다.
 * [v1.1.1] onclick 인라인 → data-prompt-msg-id + 이벤트 위임으로 전환
 */
// [v1.1.1] renderMessageBubble → chat_utils.js로 이동 (순환 import 방지)
// chat.js 및 chat_composer.js에서 chat_utils.js를 직접 import

/**
 * 새 채팅 세션 생성 모달을 표시한다.
 * [v1.0.0] ChatProfile + UserPersona 선택 후 세션을 생성한다.
 * [v1.1.1] onclick 인라인 → addEventListener로 전환
 */
export async function showNewSessionModal() {
  // 기존 모달 제거 후 새로 생성 (body 직속, 최상위 레이어)
  let modal = document.getElementById('session-modal');
  if (modal) closeDialog(modal, { remove: true, restore: false });
  modal = document.createElement('div');
  modal.id = 'session-modal';
  modal.className = 'modal';
  modal.style.cssText = '';
  document.body.appendChild(modal);

  // 의존 데이터 로드
  let chatProfiles = [];
  let userPersonas = [];
  try {
    [chatProfiles, userPersonas] = await Promise.all([
      apiGet('/chat-profiles'),
      apiGet('/user-personas'),
    ]);
  } catch { /* 빈 배열 유지 */ }

  const hasUserPersonas = userPersonas.length > 0;

  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">새 채팅 세션</h3>
      <form id="new-session-form">
        <div class="form-group">
          <label for="ns-title">세션 제목</label>
          <input type="text" id="ns-title" class="input" placeholder="예: 유리와의 첫 대화" required>
        </div>
        <div class="form-group">
          <label for="ns-chat-profile">채팅 프로필</label>
          <select id="ns-chat-profile" class="input" required>
            <option value="">선택하세요</option>
          </select>
          ${chatProfiles.length === 0 ? '<p class="text-secondary" style="font-size: 0.8rem; margin-top: 0.3rem;">먼저 설정 패널에서 채팅 프로필을 생성하세요.</p>' : ''}
        </div>
        <div class="form-group">
          <label>사용자 페르소나</label>
          ${hasUserPersonas ? `
            <select id="ns-user-persona" class="input" required>
              <option value="">선택하세요</option>
            </select>
          ` : `
            <p class="text-secondary" style="font-size: 0.8rem;">첫 사용자 역할을 직접 작성하세요.</p>
            <input type="hidden" id="ns-user-persona" value="__auto_create__">
            <input type="text" id="ns-user-name" class="input" placeholder="내 역할 이름" required>
            <textarea id="ns-user-description" class="input" rows="2" placeholder="이 세계에서의 내 역할"></textarea>
            <textarea id="ns-user-boundaries" class="input" rows="2" placeholder="넘지 말아야 할 경계"></textarea>
          `}
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" ${chatProfiles.length === 0 ? 'disabled' : ''}>생성</button>
          <button type="button" class="btn" id="btn-cancel-session">취소</button>
        </div>
      </form>
    </div>
  `;
  const addOptions = (select, rows) => {
    for (const row of rows) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = row.name; select.appendChild(option);
    }
  };
  addOptions(document.getElementById('ns-chat-profile'), chatProfiles);
  if (hasUserPersonas) addOptions(document.getElementById('ns-user-persona'), userPersonas);
  activateDialog(modal, { initialFocus: '#ns-title', label: '새 채팅 세션' });

  // 취소 버튼 이벤트 (인라인 onclick 대체)
  document.getElementById('btn-cancel-session').addEventListener('click', () => {
    closeDialog(modal, { remove: true });
  });

  document.getElementById('new-session-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const title = document.getElementById('ns-title').value;
    const chatProfileId = document.getElementById('ns-chat-profile').value;
    let userPersonaId = document.getElementById('ns-user-persona').value;

    if (!chatProfileId) {
      showToast('채팅 프로필을 선택해주세요.', 'warning');
      return;
    }

    // 자동 UserPersona 생성
    if (userPersonaId === '__auto_create__' || !userPersonaId) {
      try {
        const up = await apiPost('/user-personas', {
          name: document.getElementById('ns-user-name')?.value.trim(),
          description: document.getElementById('ns-user-description')?.value.trim() || '',
          boundaries: document.getElementById('ns-user-boundaries')?.value.trim() || '',
        });
        userPersonaId = up.id;
      } catch (err) {
        showToast(`사용자 페르소나 생성 실패: ${err.message}`, 'error', 5000);
        return;
      }
    }

    try {
      const session = await apiPost('/sessions', {
        title,
        chat_profile_id: chatProfileId,
        user_persona_id: userPersonaId,
      });
      closeDialog(modal, { remove: true });
      await loadSessions();
      await selectSession(session.id);
    } catch (err) {
      showToast(`세션 생성 실패: ${err.message}`, 'error', 5000);
    }
  });
}
