// frontend/js/pages/chat.js
// Chat-First 3-Zone 워크스페이스 오케스트레이터 (FD-13, designs.md §21)

import { apiPost, showToast } from '../api.js';
import { iconSvg } from '../icons.js';
import { getState, setState, subscribe } from '../store.js';
import { loadOlderMessages, loadSessions, showNewSessionModal, showSwitchProfileModal } from './chat_session.js';
import { invalidateSessionScope } from './chat_utils.js';
import {
  regenerateMessage,
  retryTurnAnalysis,
  rewindToMessage,
  sendMessage,
  showDynamicStateEditModal,
  showPromptSnapshot,
  showResetStateModal,
  showSceneStateEditModal,
  stopStreaming,
} from './chat_composer.js';

function syncThemeToggleButton(theme) {
  const iconHost = document.getElementById('theme-toggle-icon');
  const labelEl = document.getElementById('theme-toggle-label');
  const isDark = theme === 'dark';
  if (iconHost) iconHost.innerHTML = iconSvg(isDark ? 'sun' : 'moon');
  if (labelEl) labelEl.textContent = isDark ? '라이트 모드' : '다크 모드';
}

export async function renderChat(container, { signal } = {}, { appVersion = '', onOpenSettings = null, onToggleTheme = null } = {}) {
  signal?.addEventListener('abort', () => {
    invalidateSessionScope();
    setState('currentSessionId', null);
  }, { once: true });

  container.innerHTML = `
    <div class="chat-layout" id="chat-layout">
      <!-- Zone 1: 좌측 슬림 세션 레일 (240px, 접기 가능) -->
      <aside class="chat-sidebar" id="session-rail" aria-label="세션 목록">
        <div class="rail-header">
          <div class="rail-brand">
            <h1 class="app-title">chitchat</h1>
            <span class="app-version" aria-label="애플리케이션 버전"></span>
          </div>
          <button type="button" class="btn btn-sm btn-ghost btn-icon" id="btn-toggle-rail" aria-label="세션 레일 접기" title="세션 레일 접기">
            ${iconSvg('panelLeft')}
          </button>
        </div>
        <div class="rail-new-session">
          <button type="button" class="btn btn-primary" id="btn-new-session">
            ${iconSvg('plus')}
            <span>새 세션</span>
          </button>
        </div>
        <div id="session-list" class="session-list"></div>
        <div class="rail-footer sidebar-footer">
          <button type="button" class="btn btn-ghost rail-footer-btn" id="btn-open-settings-rail">
            ${iconSvg('settings')}
            <span>설정 및 관리</span>
          </button>
          <button type="button" class="btn btn-ghost rail-footer-btn" id="btn-toggle-theme">
            <span id="theme-toggle-icon"></span>
            <span id="theme-toggle-label">다크 모드</span>
          </button>
        </div>
      </aside>

      <!-- Zone 2: 중앙 채팅 스테이지 (1fr, 본문 max 760px) -->
      <section class="chat-main" id="chat-stage" aria-label="채팅 스테이지">
        <header class="chat-stage-header">
          <div class="chat-stage-header-left">
            <button type="button" class="btn btn-sm btn-ghost btn-icon" id="btn-stage-rail-toggle" aria-controls="session-rail" aria-expanded="true" aria-label="세션 레일 전환" title="세션 레일 전환">
              ${iconSvg('menu')}
            </button>
            <div class="chat-session-heading">
              <span class="chat-session-title" id="chat-session-title">세션을 선택하세요</span>
              <span class="chat-session-summary" id="chat-session-summary"></span>
            </div>
            <button type="button" class="btn btn-sm" id="btn-switch-profile" style="display: none;">프로필 전환</button>
          </div>
          <div class="chat-stage-header-right">
            <span class="ws-status-badge" id="ws-status-badge" role="status">
              <span class="ws-status-dot" aria-hidden="true"></span>
              <span id="ws-status-text">대기</span>
            </span>
            <button type="button" class="btn btn-sm btn-ghost" id="btn-header-info-panel" aria-controls="dynamic-state-panel" aria-expanded="true" aria-label="정보 패널 전환" title="정보 패널">
              ${iconSvg('panelRight')}
              <span>정보 패널</span>
            </button>
            <button type="button" class="btn btn-sm btn-ghost" id="btn-open-settings-header" aria-label="설정 및 관리 열기" title="설정 및 관리 (Ctrl+,)">
              ${iconSvg('settings')}
              <span>설정</span>
            </button>
          </div>
        </header>

        <div class="chat-messages" id="chat-messages">
          <div class="chat-empty">
            <div class="chat-empty-title">chitchat</div>
            <p class="chat-empty-desc">좌측 세션 레일에서 대화를 선택하거나 새 세션을 시작하세요. 공급자·페르소나·세계관 관리는 설정 패널에서 열 수 있습니다.</p>
          </div>
        </div>

        <div class="chat-input-area" id="chat-input-area" style="display: none;">
          <div class="chat-composer-inner">
            <div class="analyzing-status-bar" id="analyzing-status-bar" role="status" aria-live="polite">
              <span>장면·관계 분석 중...</span>
            </div>
            <div class="chat-input-wrapper">
              <textarea id="chat-input" class="input chat-textarea"
                placeholder="메시지를 입력하세요... (Enter 전송, Shift+Enter 줄바꿈)" rows="1"></textarea>
              <button class="btn" id="btn-preview-prompt" type="button">전송 전 확인</button>
              <button class="btn btn-primary" id="btn-send" type="button">전송</button>
            </div>
          </div>
        </div>
      </section>

      <!-- Zone 3: 우측 동적 월드 정보 패널 (320px, 접기 가능) -->
      <aside class="dynamic-state-panel" id="dynamic-state-panel" aria-label="동적 월드 정보">
        <div class="panel-header">
          <h4>동적 월드 정보</h4>
          <button type="button" class="btn btn-sm btn-ghost btn-icon" id="btn-toggle-panel" aria-label="정보 패널 접기" title="패널 접기">
            ${iconSvg('close')}
          </button>
        </div>
        <div class="panel-tabs" role="tablist" aria-label="RP 정보">
          <button type="button" class="panel-tab active" role="tab" aria-selected="true" aria-controls="tab-state" data-tab="state">상태</button>
          <button type="button" class="panel-tab" role="tab" aria-selected="false" aria-controls="tab-scene" data-tab="scene">장면</button>
          <button type="button" class="panel-tab" role="tab" aria-selected="false" aria-controls="tab-inspector" data-tab="inspector">Inspector</button>
        </div>
        <div class="panel-tab-body active" role="tabpanel" id="tab-state">
          <p class="text-secondary">세션을 선택하면 캐릭터 동적 상태가 표시됩니다.</p>
        </div>
        <div class="panel-tab-body" role="tabpanel" id="tab-scene">
          <p class="text-secondary">세션을 선택하면 장면 상태가 표시됩니다.</p>
        </div>
        <div class="panel-tab-body" role="tabpanel" id="tab-inspector">
          <div class="inspector-empty">
            <p>AI 메시지의 [프롬프트] 버튼을 클릭하면<br>조립 결과가 표시됩니다.</p>
          </div>
        </div>
      </aside>
    </div>
  `;

  const versionEl = container.querySelector('.app-version');
  if (versionEl) versionEl.textContent = appVersion || 'v1.4.0';

  syncThemeToggleButton(getState('theme'));
  const unsubTheme = subscribe('theme', (nextTheme) => syncThemeToggleButton(nextTheme));
  signal?.addEventListener('abort', unsubTheme, { once: true });

  await loadSessions({ signal });
  if (signal?.aborted) return;

  const layout = document.getElementById('chat-layout');
  const rail = document.getElementById('session-rail');
  const infoPanel = document.getElementById('dynamic-state-panel');
  const stageRailBtn = document.getElementById('btn-stage-rail-toggle');
  const headerInfoBtn = document.getElementById('btn-header-info-panel');

  const isCompactRail = () => window.matchMedia('(max-width: 1023px)').matches;
  const isCompactInfo = () => window.matchMedia('(max-width: 1279px)').matches;

  const syncResponsiveAria = () => {
    if (isCompactRail()) {
      stageRailBtn.ariaExpanded = String(rail.classList.contains('mobile-open'));
    } else {
      rail.classList.remove('mobile-open');
      stageRailBtn.ariaExpanded = String(!layout.classList.contains('rail-collapsed'));
    }
    if (isCompactInfo()) {
      headerInfoBtn.ariaExpanded = String(infoPanel.classList.contains('mobile-open'));
    } else {
      infoPanel.classList.remove('mobile-open');
      headerInfoBtn.ariaExpanded = String(!layout.classList.contains('info-collapsed'));
    }
  };
  syncResponsiveAria();
  window.addEventListener('resize', syncResponsiveAria, { signal });

  const toggleRail = () => {
    if (isCompactRail()) {
      const open = rail.classList.toggle('mobile-open');
      stageRailBtn.ariaExpanded = String(open);
      if (open) {
        document.getElementById('btn-toggle-rail')?.focus();
      } else {
        stageRailBtn.focus();
      }
    } else {
      const collapsed = layout.classList.toggle('rail-collapsed');
      stageRailBtn.ariaExpanded = String(!collapsed);
    }
  };

  const toggleInfoPanel = () => {
    if (isCompactInfo()) {
      const open = infoPanel.classList.toggle('mobile-open');
      headerInfoBtn.ariaExpanded = String(open);
      if (open) {
        document.getElementById('btn-toggle-panel')?.focus();
      } else {
        headerInfoBtn.focus();
      }
    } else {
      const collapsed = layout.classList.toggle('info-collapsed');
      headerInfoBtn.ariaExpanded = String(!collapsed);
    }
  };

  document.getElementById('btn-toggle-rail').addEventListener('click', toggleRail);
  stageRailBtn.addEventListener('click', toggleRail);
  headerInfoBtn.addEventListener('click', toggleInfoPanel);
  document.getElementById('btn-toggle-panel').addEventListener('click', () => {
    if (infoPanel.classList.contains('mobile-open')) {
      infoPanel.classList.remove('mobile-open');
      headerInfoBtn.ariaExpanded = 'false';
      headerInfoBtn.focus();
      return;
    }
    layout.classList.add('info-collapsed');
    headerInfoBtn.ariaExpanded = 'false';
    headerInfoBtn.focus();
  });

  // 클릭 오픈 설정 패널 트리거 (세션·WS 무중단 유지)
  const openSettings = () => {
    if (typeof onOpenSettings === 'function') onOpenSettings();
  };
  document.getElementById('btn-open-settings-rail').addEventListener('click', openSettings);
  document.getElementById('btn-open-settings-header').addEventListener('click', openSettings);

  // 라이트/다크 빠른 전환
  document.getElementById('btn-toggle-theme').addEventListener('click', () => {
    if (typeof onToggleTheme === 'function') onToggleTheme();
  });

  // 새 세션 / 중도 프로필 전환
  document.getElementById('btn-new-session').addEventListener('click', () => showNewSessionModal());
  document.getElementById('btn-switch-profile').addEventListener('click', () => showSwitchProfileModal());

  // 메시지 전송 / 스트리밍 중지
  document.getElementById('btn-send').addEventListener('click', () => {
    if (getState('isStreaming')) stopStreaming();
    else sendMessage();
  });

  document.getElementById('btn-preview-prompt').addEventListener('click', async () => {
    const sessionId = getState('currentSessionId');
    const content = document.getElementById('chat-input').value.trim();
    if (!sessionId || !content) return;
    try {
      const preview = await apiPost(`/sessions/${sessionId}/prompt-preview`, { content });
      if (getState('currentSessionId') !== sessionId) return;
      if (isCompactInfo()) {
        infoPanel.classList.add('mobile-open');
        headerInfoBtn.ariaExpanded = 'true';
      } else {
        layout.classList.remove('info-collapsed');
        headerInfoBtn.ariaExpanded = 'true';
      }
      document.querySelector('[data-tab="inspector"]')?.click();
      const body = document.getElementById('tab-inspector');
      if (!body) return;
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
    } catch (error) {
      showToast(`프롬프트 확인 실패: ${error.message}`, 'error', 5000);
    }
  });

  document.getElementById('chat-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (getState('isStreaming')) {
        showToast('응답 생성 중입니다. 완료되거나 중지한 뒤 전송하세요.', 'info', 2500);
        return;
      }
      sendMessage();
    }
  });

  // 우측 패널 탭 전환 (ARIA + 화살표 키)
  document.querySelectorAll('.panel-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.panel-tab').forEach(t => {
        t.classList.remove('active');
        t.ariaSelected = 'false';
      });
      document.querySelectorAll('.panel-tab-body').forEach(b => b.classList.remove('active'));
      tab.classList.add('active');
      tab.ariaSelected = 'true';
      document.getElementById(`tab-${tab.dataset.tab}`)?.classList.add('active');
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

  // 모바일 드로어 Escape 닫기 (#settings-panel이나 모달이 열려 있지 않을 때)
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || getState('settingsPanelOpen')) return;
    if (infoPanel?.classList.contains('mobile-open')) {
      infoPanel.classList.remove('mobile-open');
      headerInfoBtn.ariaExpanded = 'false';
      headerInfoBtn.focus();
    } else if (rail?.classList.contains('mobile-open')) {
      rail.classList.remove('mobile-open');
      stageRailBtn.ariaExpanded = 'false';
      stageRailBtn.focus();
    }
  }, { signal });

  // 메시지 액션 이벤트 위임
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
    const regenBtn = e.target.closest('[data-regen-msg-id]');
    if (regenBtn) {
      regenerateMessage(regenBtn.dataset.regenMsgId);
      return;
    }
    const retryBtn = e.target.closest('[data-retry-msg-id]');
    if (retryBtn) {
      retryTurnAnalysis(retryBtn.dataset.retryMsgId);
      return;
    }
    const rewindBtn = e.target.closest('[data-rewind-msg-id]');
    if (rewindBtn) {
      rewindToMessage(rewindBtn.dataset.rewindMsgId);
      return;
    }
  }, { signal });

  // 우측 정보 패널 수동 상태 편집 / 초기화 이벤트 위임
  infoPanel.addEventListener('click', (e) => {
    const actionEl = e.target.closest('[data-action]');
    if (!actionEl) return;
    switch (actionEl.dataset.action) {
      case 'editSceneState': showSceneStateEditModal(); break;
      case 'editDynamicState': showDynamicStateEditModal(actionEl.dataset.characterId); break;
      case 'resetState': showResetStateModal(actionEl.dataset.scope || 'all'); break;
    }
  }, { signal });
}
