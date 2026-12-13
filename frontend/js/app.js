// frontend/js/app.js
// Chat-First 3-Zone 워크스페이스 + 클릭 오픈 #settings-panel 오케스트레이터 (FD-13)
//
// Invariant: #settings-panel 열기/탭 전환/닫기 중 활성 채팅 세션·WebSocket·스크롤을
// 절대 중단하지 않는다 (disconnectWebSocket 호출 금지).

import { apiGet, apiPut, showToast } from './api.js';
import { activateDialog, closeChildDialogs, closeDialog, getTopDialogModal, isDialogOpen } from './dialog.js';
import { getState, setState } from './store.js';
import { renderChat } from './pages/chat.js';
import { refreshActiveSessionHeader } from './pages/chat_session.js';
import { renderProviders } from './pages/providers.js';
import { renderModels } from './pages/models.js';
import { renderPersonas } from './pages/personas.js';
import { renderUserPersonas } from './pages/user_personas.js';
import { renderLorebooks } from './pages/lorebooks.js';
import { renderWorldbooks } from './pages/worldbooks.js';
import { renderChatProfiles } from './pages/chat_profiles.js';
import { renderPromptOrder } from './pages/prompt_order.js';
import { renderSettings, applyFontSize, applyTheme } from './pages/settings.js';

const chatWorkspace = document.getElementById('chat-workspace');
const settingsPanel = document.getElementById('settings-panel');
const pageContainer = document.getElementById('settings-panel-content');
const closeSettingsBtn = document.getElementById('btn-close-settings-panel');
const settingsNavItems = [...document.querySelectorAll('#settings-panel .nav-item[data-page]')];

let settingsAbortController = null;
let navigationGeneration = 0;

const SETTINGS_RENDERERS = {
  'providers': renderProviders,
  'models': renderModels,
  'personas': renderPersonas,
  'user-personas': renderUserPersonas,
  'lorebooks': renderLorebooks,
  'worldbooks': renderWorldbooks,
  'chat-profiles': renderChatProfiles,
  'prompt-order': renderPromptOrder,
  'settings': renderSettings,
};

function updateSettingsNavActive(pageName) {
  settingsNavItems.forEach(item => {
    const active = item.dataset.page === pageName;
    item.classList.toggle('active', active);
    item.setAttribute('aria-selected', String(active));
  });
}

/**
 * #settings-panel 내부 탭을 전환한다.
 * Primary GET은 전용 AbortController로 취소하되, 배경 채팅 세션과 WS는 유지한다.
 */
export async function navigateSettingsTab(pageName) {
  const targetPage = SETTINGS_RENDERERS[pageName] ? pageName : 'chat-profiles';
  const generation = ++navigationGeneration;
  settingsAbortController?.abort();
  settingsAbortController = new AbortController();
  const signal = settingsAbortController.signal;

  // 이전 탭에서 열린 하위 모달만 닫고 #settings-panel 자체는 유지
  closeChildDialogs({ preserveModal: settingsPanel, restore: false });

  updateSettingsNavActive(targetPage);
  setState('settingsTab', targetPage);
  setState('currentPage', targetPage);

  const render = SETTINGS_RENDERERS[targetPage];
  try {
    await render(pageContainer, { signal, generation });
  } catch (error) {
    if (error.name === 'AbortError' || signal.aborted || generation !== navigationGeneration) return;
    throw error;
  }
}

function handleSettingsPanelClosed() {
  navigationGeneration += 1;
  settingsAbortController?.abort();
  settingsAbortController = null;
  setState('settingsPanelOpen', false);
  setState('currentPage', 'chat');
  // 닫기 시 변경된 프로필/테마/폰트를 활성 채팅 헤더에 비파괴 반영 (WS·세션 유지)
  refreshActiveSessionHeader().catch(() => {});
}

export async function openSettingsPanel(initialTab = null) {
  const defaultTab = getState('hasProviders') === false
    ? 'providers'
    : (getState('settingsTab') || 'chat-profiles');
  const targetTab = initialTab || defaultTab;
  const alreadyOpen = isDialogOpen(settingsPanel);

  settingsPanel.style.display = 'flex';
  setState('settingsPanelOpen', true);
  updateSettingsNavActive(targetTab);

  if (!alreadyOpen) {
    activateDialog(settingsPanel, {
      initialFocus: `#settings-panel .nav-item[data-page="${targetTab}"]`,
      labelledBy: 'settings-panel-title',
      onClose: handleSettingsPanelClosed,
    });
  }

  await navigateSettingsTab(targetTab);
}

export function closeSettingsPanel() {
  if (!isDialogOpen(settingsPanel) && settingsPanel.style.display === 'none') return;
  closeChildDialogs({ preserveModal: settingsPanel, restore: false });
  closeDialog(settingsPanel, { remove: false, restore: true });
}

export async function toggleThemeQuick() {
  const nextTheme = getState('theme') === 'dark' ? 'light' : 'dark';
  applyTheme(nextTheme);
  try {
    await apiPut('/settings', { theme: nextTheme });
  } catch (err) {
    showToast(`테마 저장 실패: ${err.message}`, 'error', 4000);
  }
}

// #settings-panel 메뉴 클릭 및 키보드(화살표) 네비게이션
settingsNavItems.forEach(item => {
  item.addEventListener('click', () => {
    navigateSettingsTab(item.dataset.page);
  });
  item.addEventListener('keydown', (event) => {
    if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const idx = settingsNavItems.indexOf(item);
    const next = event.key === 'Home' ? 0
      : event.key === 'End' ? settingsNavItems.length - 1
        : (idx + ((event.key === 'ArrowDown' || event.key === 'ArrowRight') ? 1 : -1) + settingsNavItems.length) % settingsNavItems.length;
    settingsNavItems[next].focus();
    settingsNavItems[next].click();
  });
});

closeSettingsBtn?.addEventListener('click', () => {
  closeSettingsPanel();
});

// 배경 스크림 클릭으로 닫기
settingsPanel?.addEventListener('click', (event) => {
  if (event.target === settingsPanel) {
    closeSettingsPanel();
  }
});

// 빈 상태 바로가기 등 페이지 내부에서 설정 탭 이동을 요청할 때 사용한다 (순환 import 방지)
document.addEventListener('chitchat:navigate-settings', (event) => {
  const tab = event.detail?.tab;
  if (tab && SETTINGS_RENDERERS[tab]) {
    openSettingsPanel(tab);
  }
});

// 전역 단축키: Ctrl+, (macOS Cmd+,)로 #settings-panel 열기/닫기
// 채팅 영역 .modal(z-index: 1400)이 최상단에 열려 있으면 z-index/포커스 역전을 막기 위해 무시한다.
document.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === ',') {
    event.preventDefault();
    if (getState('settingsPanelOpen')) {
      closeSettingsPanel();
    } else {
      const topModal = getTopDialogModal();
      if (topModal && topModal !== settingsPanel) return;
      openSettingsPanel();
    }
  }
});

// 초기화: 라이트 테마 기본 + 저장 설정 적용 + Chat-First 3-Zone 마운트
async function init() {
  let healthData = null;
  try {
    const res = await fetch('/api/health');
    healthData = await res.json();
  } catch (err) {
    console.error('서버 연결 실패:', err);
  }

  // 저장된 설정(테마, 폰트, 기본 Provider) 및 공급자 존재 여부 로드
  applyTheme('light');
  applyFontSize('medium');
  try {
    const [settings, providers] = await Promise.all([
      apiGet('/settings'),
      apiGet('/providers').catch(() => null),
    ]);
    applyTheme(settings.theme || 'light');
    applyFontSize(settings.font_size || 'medium');
    setState('defaultProviderId', settings.default_provider_id || '');
    setState('vibeOutputLanguage', settings.vibe_output_language || 'ko');
    if (Array.isArray(providers)) {
      setState('hasProviders', providers.length > 0);
    }
  } catch {
    // 설정 로드 실패 시 기본값 유지 (light, 15px)
  }

  // Chat-First 3-Zone 워크스페이스 렌더링
  try {
    await renderChat(chatWorkspace, {}, {
      appVersion: healthData?.version ? `v${healthData.version}` : '',
      onOpenSettings: (tab) => openSettingsPanel(tab),
      onToggleTheme: () => toggleThemeQuick(),
    });
    const data = healthData;
    const versionEl = document.querySelector('.app-version');
    if (versionEl && data?.version) versionEl.textContent = `v${data.version}`;
  } catch (err) {
    console.error('초기 채팅 워크스페이스 렌더링 실패:', err);
    const card = document.createElement('div');
    card.className = 'card';
    const heading = document.createElement('h2');
    heading.textContent = '초기화 오류';
    const message = document.createElement('p');
    message.className = 'text-secondary';
    message.textContent = '화면을 초기화하지 못했습니다. 새로고침 후 다시 시도하세요.';
    card.append(heading, message);
    chatWorkspace.replaceChildren(card);
  }
}

init().catch(err => {
  console.error('init() 전체 실패:', err);
});
