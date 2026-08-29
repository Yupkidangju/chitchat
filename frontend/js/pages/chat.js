// frontend/js/pages/chat.js
// [v1.0.0] 채팅 페이지 오케스트레이터 — DD-11 모듈 분리
//
// 레이아웃 렌더링 + 이벤트 바인딩만 담당한다.
// 실제 비즈니스 로직은 하위 모듈에 위임:
//   - chat_session.js: 세션 CRUD + 모달
//   - chat_composer.js: WebSocket + 메시지 전송 + Inspector

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';

import { getState, setState } from '../store.js';

import { loadOlderMessages, loadSessions, showNewSessionModal } from './chat_session.js';

import { sendMessage, stopStreaming, showPromptSnapshot } from './chat_composer.js';

// 전역 공유 상태 → store.js로 이동 완료
/**
 * 채팅 페이지를 렌더링한다.
 * 레이아웃 HTML을 생성하고, 이벤트 핸들러를 바인딩한다.
 * @param {HTMLElement} container
 */
export async function renderChat(container, { signal } = {}) {
  container.innerHTML = `
    <div class="chat-layout">
      <div class="chat-sidebar">
        <div class="chat-sidebar-header">
          <h3>💬 세션 목록</h3>
          <button class="btn btn-sm btn-primary" id="btn-new-session">+</button>
        </div>
        <div id="session-list" class="session-list"></div>
      </div>
      <div class="chat-main">
        <button type="button" class="btn btn-sm mobile-inspector-button" id="btn-mobile-inspector" aria-controls="dynamic-state-panel" aria-expanded="false">📊 정보 패널</button>
        <div class="chat-messages" id="chat-messages">
          <div class="chat-empty">
            <div style="font-size: 3rem;">💬</div>
            <p>세션을 선택하거나 새로 생성하세요.</p>
          </div>
        </div>
        <div class="chat-input-area" id="chat-input-area" style="display: none;">
          <div class="chat-input-wrapper">
            <textarea id="chat-input" class="input chat-textarea"
              placeholder="메시지를 입력하세요..." rows="1"></textarea>
            <button class="btn" id="btn-preview-prompt" type="button">전송 전 확인</button>
            <button class="btn btn-primary" id="btn-send">전송</button>
          </div>
        </div>
      </div>
      <div class="dynamic-state-panel" id="dynamic-state-panel">
        <div class="panel-header">
          <h4>📊 정보</h4>
          <button class="btn btn-sm" id="btn-toggle-panel" title="패널 접기">◀</button>
        </div>
        <div class="panel-tabs" role="tablist" aria-label="RP 정보">
          <button class="panel-tab active" role="tab" aria-selected="true" aria-controls="tab-state" data-tab="state">🎭 상태</button>
          <button class="panel-tab" role="tab" aria-selected="false" aria-controls="tab-scene" data-tab="scene">🎬 장면</button>
          <button class="panel-tab" role="tab" aria-selected="false" aria-controls="tab-inspector" data-tab="inspector">🔍 Inspector</button>
        </div>
        <div class="panel-tab-body active" role="tabpanel" id="tab-state">
          <p class="text-secondary">세션을 선택하면 캐릭터 동적 상태가 표시됩니다.</p>
        </div>
        <div class="panel-tab-body" role="tabpanel" id="tab-scene">
          <p class="text-secondary">세션을 선택하면 장면 상태가 표시됩니다.</p>
        </div>
        <div class="panel-tab-body" role="tabpanel" id="tab-inspector">
          <div class="inspector-empty">
            <div class="inspector-empty-icon">🔍</div>
            <p>AI 메시지의 [프롬프트] 버튼을 클릭하면<br>조립 결과가 표시됩니다.</p>
          </div>
        </div>
      </div>
    </div>
  `;

  // 세션 목록 로드 (chat_session.js)
  await loadSessions({ signal });
  if (signal?.aborted) return;

  // --- 이벤트 바인딩 ---

  // 새 세션 버튼 (chat_session.js)
  document.getElementById('btn-new-session').addEventListener('click', () => {
    showNewSessionModal();
  });

  // [v1.1.1] 메시지 전송 / 스트리밍 중지 — 상태에 따라 분기 (chat_composer.js)
  document.getElementById('btn-send').addEventListener('click', () => {
    if (getState('isStreaming')) {
      stopStreaming();
    } else {
      sendMessage();
    }
  });
  document.getElementById('btn-preview-prompt').addEventListener('click', async () => {
    const sessionId = getState('currentSessionId');
    const content = document.getElementById('chat-input').value.trim();
    if (!sessionId || !content) return;
    try {
      const preview = await apiPost(`/sessions/${sessionId}/prompt-preview`, { content });
      const panel = document.getElementById('dynamic-state-panel');
      panel?.classList.add('mobile-open');
      document.querySelector('[data-tab="inspector"]')?.click();
      const body = document.getElementById('tab-inspector');
      body.replaceChildren();
      const heading = document.createElement('h5');
      heading.textContent = `전송 전 Provider payload · ${preview.provider_payload_bytes} bytes`;
      body.appendChild(heading);
      for (const message of preview.provider_messages) {
        const block = document.createElement('pre');
        block.className = 'prompt-payload';
        block.textContent = `[${message.role}]\n${message.content}`;
        body.appendChild(block);
      }
    } catch (error) { showToast(`프롬프트 확인 실패: ${error.message}`, 'error', 5000); }
  });
  document.getElementById('chat-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // 패널 접기/펼치기
  document.getElementById('btn-toggle-panel').addEventListener('click', () => {
    const panel = document.getElementById('dynamic-state-panel');
    panel.classList.toggle('collapsed');
    const btn = document.getElementById('btn-toggle-panel');
    btn.textContent = panel.classList.contains('collapsed') ? '▶' : '◀';
  });
  document.getElementById('btn-mobile-inspector').addEventListener('click', (event) => {
    const panel = document.getElementById('dynamic-state-panel');
    panel.classList.toggle('mobile-open');
    event.currentTarget.ariaExpanded = String(panel.classList.contains('mobile-open'));
  });

  // [v1.0.0] 탭 전환
  document.querySelectorAll('.panel-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.panel-tab').forEach(t => t.classList.remove('active'));
      document.querySelectorAll('.panel-tab').forEach(t => { t.ariaSelected = 'false'; });
      document.querySelectorAll('.panel-tab-body').forEach(b => b.classList.remove('active'));
      tab.classList.add('active');
      tab.ariaSelected = 'true';
      const targetId = 'tab-' + tab.dataset.tab;
      document.getElementById(targetId)?.classList.add('active');
      if (tab.dataset.tab === 'scene') {
        import('./chat_composer.js').then(mod => mod.refreshSceneState());
      } else if (tab.dataset.tab === 'state') {
        import('./chat_composer.js').then(mod => mod.refreshDynamicState());
      }
    });
    tab.addEventListener('keydown', (event) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const tabs = [...document.querySelectorAll('.panel-tab')];
      const current = tabs.indexOf(tab);
      const next = event.key === 'Home' ? 0
        : event.key === 'End' ? tabs.length - 1
          : (current + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      tabs[next].focus();
      tabs[next].click();
    });
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      const panel = document.getElementById('dynamic-state-panel');
      if (panel?.classList.contains('mobile-open')) {
        panel.classList.remove('mobile-open');
        const inspectorButton = document.getElementById('btn-mobile-inspector');
        if (inspectorButton) inspectorButton.ariaExpanded = 'false';
        document.getElementById('btn-mobile-inspector')?.focus();
      }
    }
  }, { signal });

  // [v1.1.1] 프롬프트 Inspector 및 턴 결과 이벤트 위임
  document.getElementById('chat-messages').addEventListener('click', (e) => {
    if (e.target.closest('#btn-load-older')) {
      loadOlderMessages();
      return;
    }
    const promptBtn = e.target.closest('[data-prompt-msg-id]');
    if (promptBtn) {
      showPromptSnapshot(promptBtn.dataset.promptMsgId);
      return;
    }
    const turnBtn = e.target.closest('[data-turn-msg-id]');
    if (turnBtn) {
      import('./chat_composer.js').then(mod => mod.showTurnResult(turnBtn.dataset.turnMsgId));
      return;
    }
  }, { signal });
}
