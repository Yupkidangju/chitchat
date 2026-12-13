// scripts/verify_phase4_chat_first_ui.mjs
// Phase 4 + Round 2 Batch C E2E 검증:
// - Chat-First 3-Zone 워크스페이스, #sidebar 제거, Zero-Emoji Chrome
// - Monochrome Editorial B&W 라이트/다크 테마 + WCAG AA 토큰 + --block-1..9 + --font-size-base
// - #settings-panel 단일 ARIA tablist(9탭), 키보드(Ctrl+, / Tab 트랩 / Esc / z-index 보호)
// - 동일 WebSocket 인스턴스(0 재연결) & #chat-messages.scrollTop 무중단 유지
// - 실편집 PUT + apiError 422 details 노출 + 반응형(<1024px 풀스크린/드로어 자동닫힘, <600px 0px 오버플로)
// - 테스트 픽스처 자동 정리 (finally)

import http from 'node:http';

const debugPort = process.env.CHITCHAT_CDP_PORT || '9223';
const appUrl = process.env.CHITCHAT_VERIFY_URL || 'http://127.0.0.1:8000';
const target = await fetch(
  `http://127.0.0.1:${debugPort}/json/new?${encodeURIComponent(appUrl)}`,
  { method: 'PUT' },
).then(response => response.json());
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  socket.onopen = resolve;
  socket.onerror = reject;
});

let nextId = 0;
const pending = new Map();
const runtimeErrors = [];
let ignoreExpected422NetworkLog = false;
socket.onmessage = event => {
  const message = JSON.parse(event.data);
  if (message.id) {
    const waiter = pending.get(message.id);
    if (!waiter) return;
    pending.delete(message.id);
    if (message.error) waiter.reject(message.error);
    else waiter.resolve(message.result);
  } else if (message.method === 'Runtime.exceptionThrown') {
    runtimeErrors.push(message.params);
  } else if (message.method === 'Log.entryAdded' && message.params.entry.level === 'error') {
    const entry = message.params.entry;
    if (ignoreExpected422NetworkLog && entry.source === 'network' && String(entry.text || '').includes('422')) {
      return;
    }
    runtimeErrors.push(message.params);
  }
};

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
}

const sleep = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));
async function evaluate(expression) {
  const response = await call('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  });
  if (response.exceptionDetails) throw new Error(JSON.stringify(response.exceptionDetails));
  return response.result.value;
}

async function pressKey(key, { code = key, modifiers = 0, windowsVirtualKeyCode = 0 } = {}) {
  await call('Input.dispatchKeyEvent', {
    type: 'keyDown', key, code, modifiers, windowsVirtualKeyCode,
  });
  await call('Input.dispatchKeyEvent', {
    type: 'keyUp', key, code, modifiers, windowsVirtualKeyCode,
  });
}

await call('Runtime.enable');
await call('Log.enable');
await call('Page.enable');
await call('Page.addScriptToEvaluateOnNewDocument', {
  source: `(() => {
    const NativeWebSocket = window.WebSocket;
    window.__wsStats = { created: 0, closed: 0, sockets: [] };
    window.WebSocket = function WrappedWebSocket(...args) {
      const ws = new NativeWebSocket(...args);
      window.__wsStats.created += 1;
      window.__wsStats.sockets.push(ws);
      ws.addEventListener('close', () => { window.__wsStats.closed += 1; });
      return ws;
    };
    window.WebSocket.prototype = NativeWebSocket.prototype;
    window.WebSocket.CONNECTING = NativeWebSocket.CONNECTING;
    window.WebSocket.OPEN = NativeWebSocket.OPEN;
    window.WebSocket.CLOSING = NativeWebSocket.CLOSING;
    window.WebSocket.CLOSED = NativeWebSocket.CLOSED;
  })();`,
});

await call('Emulation.setDeviceMetricsOverride', {
  width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
});
await call('Page.navigate', { url: appUrl });
await sleep(700);

const checks = {};
const createdIds = {
  sessionId: '',
  chatProfileId: '',
  personaId: '',
  userPersonaId: '',
  modelProfileId: '',
  providerId: '',
};

const mockLmServer = http.createServer((req, res) => {
  res.writeHead(200, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ data: [{ id: 'mock-model', object: 'model' }] }));
});
await new Promise(resolve => mockLmServer.listen(0, '127.0.0.1', resolve));
const mockLmBaseUrl = `http://127.0.0.1:${mockLmServer.address().port}/v1`;

try {
  // 1. Chat-First 3-Zone 구조 + #sidebar 제거 + Zero-Emoji Chrome + Light 토큰 + --block-1..9
  checks.chatFirstAndLightTheme = await evaluate(`(() => {
    const csRoot = getComputedStyle(document.documentElement);
    const csBody = getComputedStyle(document.body);
    const rail = document.getElementById('session-rail');
    const stage = document.getElementById('chat-stage');
    const info = document.getElementById('dynamic-state-panel');
    const emojiRe = /[\\u{1F300}-\\u{1FAFF}\\u{2600}-\\u{27BF}]/u;
    const chromeText = [
      rail?.textContent || '',
      document.querySelector('.chat-stage-header')?.textContent || '',
      info?.textContent || '',
      document.getElementById('settings-panel')?.textContent || '',
    ].join(' ');
    const bgTertiary = csRoot.getPropertyValue('--bg-tertiary').trim();
    const blockTokens = Array.from({ length: 9 }, (_, i) => csRoot.getPropertyValue('--block-' + (i + 1)).trim());
    return {
      noLegacySidebar: document.getElementById('sidebar') === null,
      threeZonesVisible: Boolean(rail && stage && info
        && rail.getBoundingClientRect().width >= 200
        && stage.getBoundingClientRect().width >= 400
        && info.getBoundingClientRect().width >= 280),
      zeroEmojiChrome: !emojiRe.test(chromeText),
      defaultThemeLight: document.documentElement.dataset.theme === 'light',
      bgPrimary: csRoot.getPropertyValue('--bg-primary').trim(),
      textPrimary: csRoot.getPropertyValue('--text-primary').trim(),
      accentPrimary: csRoot.getPropertyValue('--accent-primary').trim(),
      borderWidth: csRoot.getPropertyValue('--border-width').trim(),
      hasAllSixVars: ['--accent', '--danger', '--danger-solid', '--success', '--bg-sidebar', '--surface-elevated', '--font-mono']
        .every(v => csRoot.getPropertyValue(v).trim().length > 0),
      lightBlockTokensDistinct: blockTokens.every(c => c.length > 0 && c !== bgTertiary),
      bodyFontSize: csBody.fontSize,
    };
  })()`);

  // 2. 다크 모드 토글 + Dark --block-1..9 불가시 회귀 차단 확인 후 Light 복원
  await evaluate(`document.getElementById('btn-toggle-theme').click()`);
  await sleep(150);
  checks.darkThemeToggle = await evaluate(`(() => {
    const csRoot = getComputedStyle(document.documentElement);
    const bgTertiary = csRoot.getPropertyValue('--bg-tertiary').trim();
    const blockTokens = Array.from({ length: 9 }, (_, i) => csRoot.getPropertyValue('--block-' + (i + 1)).trim());
    return {
      themeDark: document.documentElement.dataset.theme === 'dark',
      bgPrimary: csRoot.getPropertyValue('--bg-primary').trim(),
      textPrimary: csRoot.getPropertyValue('--text-primary').trim(),
      textMuted: csRoot.getPropertyValue('--text-muted').trim(),
      accentPrimary: csRoot.getPropertyValue('--accent-primary').trim(),
      darkBlockTokensDistinct: blockTokens.every(c => c.length > 0 && c !== bgTertiary),
    };
  })()`);
  await evaluate(`document.getElementById('btn-toggle-theme').click()`);
  await sleep(150);

  // 3. 키보드 A11y: Ctrl+, 열기 -> 비포커스 영역 클릭 후 Tab 트랩 -> Esc 닫기 -> 채팅 .modal 위 Ctrl+, 무시
  await evaluate(`document.getElementById('btn-open-settings-header').focus()`);
  await pressKey(',', { code: 'Comma', modifiers: 2, windowsVirtualKeyCode: 188 });
  await sleep(150);
  const openedByShortcut = await evaluate(`document.getElementById('settings-panel')?.style.display === 'flex'`);
  // 비포커스 영역 클릭 시뮬레이션(body로 포커스 이탈) 후 Tab으로 포커스 회수 확인
  await evaluate(`document.activeElement?.blur?.(); document.body.focus();`);
  await pressKey('Tab', { code: 'Tab', windowsVirtualKeyCode: 9 });
  await sleep(60);
  const focusReclaimed = await evaluate(`document.getElementById('settings-panel').contains(document.activeElement)`);
  // Esc로 닫고 원래 트리거로 포커스 복원 확인
  await pressKey('Escape', { code: 'Escape', windowsVirtualKeyCode: 27 });
  await sleep(120);
  const closedByEsc = await evaluate(`({
    closed: document.getElementById('settings-panel')?.style.display === 'none',
    restoredToTrigger: document.activeElement?.id === 'btn-open-settings-header',
  })`);

  // 채팅 모달(#session-modal, z-index: 1400) 열린 상태에서 Ctrl+, 시 #settings-panel(1200) 미오픈 확인
  await evaluate(`document.getElementById('btn-new-session').click()`);
  await sleep(180);
  const chatModalOpened = await evaluate(`document.getElementById('session-modal') !== null`);
  await pressKey(',', { code: 'Comma', modifiers: 2, windowsVirtualKeyCode: 188 });
  await sleep(100);
  const noZIndexInversion = await evaluate(`document.getElementById('settings-panel')?.style.display === 'none'`);
  await pressKey('Escape', { code: 'Escape', windowsVirtualKeyCode: 27 });
  await sleep(100);
  const chatModalClosedByEsc = await evaluate(`(() => {
    const m = document.getElementById('session-modal');
    return !m || m.style.display === 'none';
  })()`);
  checks.keyboardAndModalTrap = {
    openedByShortcut,
    focusReclaimed,
    closedByEsc: closedByEsc.closed,
    restoredToTrigger: closedByEsc.restoredToTrigger,
    chatModalOpened,
    noZIndexInversion,
    chatModalClosedByEsc,
  };

  // 4. 기본 픽스처 생성
  const sessionInfo = await evaluate(`(async () => {
    const api = async (path, method = 'GET', body = null) => {
      const res = await fetch('/api' + path, body
        ? { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
        : { method });
      if (!res.ok) throw new Error(method + ' ' + path + ' -> ' + res.status + ' ' + await res.text());
      return res.json();
    };
    const suffix = Date.now();
    const prov = await api('/providers', 'POST', { name: 'P4Prov-' + suffix, provider_kind: 'lm_studio', base_url: ${JSON.stringify(mockLmBaseUrl)}, timeout_seconds: 60 });
    await api('/providers/' + prov.id + '/test', 'POST', {});
    await api('/providers/' + prov.id + '/fetch-models', 'POST', {});
    const model = await api('/model-profiles', 'POST', { name: 'P4Model-' + suffix, provider_profile_id: prov.id, model_id: 'mock-model', settings_json: '{}' });
    const up = await api('/user-personas', 'POST', { name: 'P4User-' + suffix, description: 'user', speaking_style: '', boundaries: '', enabled: true });
    return { provId: prov.id, modelId: model.id, upId: up.id, suffix };
  })()`);
  createdIds.providerId = sessionInfo.provId;
  createdIds.modelProfileId = sessionInfo.modelId;
  createdIds.userPersonaId = sessionInfo.upId;

  // 5. 설정 패널 단일 ARIA tablist(9탭) 확인 + R2-H09 apiError 422 details 확인
  await evaluate(`document.getElementById('btn-open-settings-header').click()`);
  await sleep(150);
  checks.settingsPanelDialog = await evaluate(`(() => {
    const panel = document.getElementById('settings-panel');
    const tablists = panel.querySelectorAll('[role="tablist"]');
    const tabs = [...panel.querySelectorAll('[role="tablist"] [role="tab"][data-page]')].map(el => el.dataset.page);
    return {
      isOpen: panel.style.display === 'flex',
      roleDialog: panel.role === 'dialog' || panel.getAttribute('role') === 'dialog',
      ariaModal: panel.ariaModal === 'true' || panel.getAttribute('aria-modal') === 'true',
      singleTablist: tablists.length === 1,
      tabCount: tabs.length,
      allNineTabs: ['chat-profiles', 'personas', 'user-personas', 'lorebooks', 'worldbooks', 'prompt-order', 'providers', 'models', 'settings']
        .every(t => tabs.includes(t)),
    };
  })()`);

  ignoreExpected422NetworkLog = true;
  checks.apiErrorDetails = await evaluate(`(async () => {
    const { apiPost } = await import('/js/api.js');
    try {
      await apiPost('/providers', { name: 'InvalidTimeout', provider_kind: 'lm_studio', timeout_seconds: 1 });
      return { rejected: false, hasFieldDetail: false, message: '' };
    } catch (err) {
      return {
        rejected: true,
        hasFieldDetail: err.message.includes('timeout_seconds'),
        message: err.message,
      };
    }
  })()`);
  await sleep(60);
  ignoreExpected422NetworkLog = false;

  // 6. MED-06: 수동 AI 페르소나 생성
  await evaluate(`document.querySelector('#settings-panel [data-page="personas"]').click()`);
  await sleep(180);
  checks.manualPersonaCreate = await evaluate(`(async () => {
    document.getElementById('btn-manual-persona').click();
    await new Promise(r => setTimeout(r, 80));
    document.getElementById('mp-c-name').value = 'P4ManualChar';
    document.getElementById('mp-c-occupation').value = 'Archivist';
    document.getElementById('mp-c-tension').value = 'Quiet observer';
    document.getElementById('manual-persona-form').requestSubmit();
    await new Promise(r => setTimeout(r, 250));
    const list = await fetch('/api/personas').then(r => r.json());
    const created = list.find(p => p.name === 'P4ManualChar');
    return { created: Boolean(created), id: created?.id || '' };
  })()`);
  createdIds.personaId = checks.manualPersonaCreate.id;

  // 7. CRIT-08: UserPersona reset 시 hidden #up-id 명시 초기화
  await evaluate(`document.querySelector('#settings-panel [data-page="user-personas"]').click()`);
  await sleep(180);
  checks.userPersonaReset = await evaluate(`(() => {
    const editBtn = [...document.querySelectorAll('#up-list button')].find(b => b.textContent === '편집');
    editBtn.click();
    const idAfterEdit = document.getElementById('up-id').value;
    document.getElementById('btn-up-reset').click();
    const idAfterReset = document.getElementById('up-id').value;
    return { hadIdOnEdit: idAfterEdit.length > 0, clearedOnReset: idAfterReset === '' };
  })()`);

  // 8. ChatProfile 생성 후 PromptOrder 검증 (필수 블록 잠금 + 기본값 초기화)
  const cpRes = await evaluate(`(async () => {
    const defaultOrder = JSON.stringify([
      { kind: 'system_base', enabled: true, order_index: 0 },
      { kind: 'ai_persona', enabled: true, order_index: 10 },
      { kind: 'worldbook', enabled: true, order_index: 20 },
      { kind: 'lorebook', enabled: true, order_index: 30 },
      { kind: 'user_persona', enabled: true, order_index: 40 },
      { kind: 'chat_history', enabled: true, order_index: 50 },
      { kind: 'current_input', enabled: true, order_index: 60 },
    ]);
    const res = await fetch('/api/chat-profiles', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: 'P4ChatProfile',
        model_profile_id: ${JSON.stringify(sessionInfo.modelId)},
        ai_persona_ids: [${JSON.stringify(checks.manualPersonaCreate.id)}],
        lorebook_ids: [], worldbook_ids: [],
        prompt_order_json: defaultOrder, system_base: 'Editorial test',
      }),
    });
    return res.json();
  })()`);
  createdIds.chatProfileId = cpRes.id;

  await evaluate(`document.querySelector('#settings-panel [data-page="prompt-order"]').click()`);
  await sleep(180);
  checks.promptOrderControls = await evaluate(`(async () => {
    const select = document.getElementById('po-profile-select');
    select.value = ${JSON.stringify(cpRes.id)};
    select.dispatchEvent(new Event('change', { bubbles: true }));
    await new Promise(r => setTimeout(r, 150));
    const items = [...document.querySelectorAll('.prompt-block-item')];
    const toggles = items.map(item => {
      const key = item.querySelector('.block-key')?.textContent || '';
      const cb = item.querySelector('.po-block-enabled');
      return { key, disabled: Boolean(cb?.disabled), checked: Boolean(cb?.checked) };
    });
    const sysLocked = toggles.some(t => t.key.includes('system_base') && t.disabled && t.checked);
    const inputLocked = toggles.some(t => t.key.includes('current_input') && t.disabled && t.checked);
    const optionalUnlocked = toggles.some(t => t.key.includes('worldbook') && !t.disabled);
    const hasResetBtn = document.getElementById('btn-reset-order') !== null;
    return { sysLocked, inputLocked, optionalUnlocked, hasResetBtn };
  })()`);

  // 9. CRIT-06 + R2-M08 + P0~P2: Providers 동적 폼(Gemini/OpenRouter/LM Studio) + 실편집 PUT + Models 구조화 폼/검색/새로고침 + ChatProfiles 편집 확인
  await evaluate(`document.querySelector('#settings-panel [data-page="providers"]').click()`);
  await sleep(150);
  checks.providerDynamicForm = await evaluate(`(async () => {
    document.getElementById('btn-add-provider').click();
    await new Promise(r => setTimeout(r, 80));
    const kind = document.getElementById('pf-kind');
    const baseGroup = document.getElementById('pf-baseurl-group');
    const baseInput = document.getElementById('pf-baseurl');
    const keyInput = document.getElementById('pf-apikey');
    const geminiNotice = document.getElementById('pf-gemini-notice');
    const enabledCheck = document.getElementById('pf-enabled');

    // Gemini default
    const geminiOk = kind.value === 'gemini'
      && baseGroup.style.display === 'none'
      && geminiNotice.style.display === 'block'
      && keyInput.required === true
      && keyInput.placeholder.includes('AIza');

    // Switch to OpenRouter
    kind.value = 'openrouter';
    kind.dispatchEvent(new Event('change'));
    const openrouterOk = baseGroup.style.display === 'block'
      && baseInput.readOnly === true
      && baseInput.value === 'https://openrouter.ai/api/v1'
      && keyInput.required === true
      && keyInput.placeholder.includes('sk-or');

    // Switch to LM Studio
    kind.value = 'lm_studio';
    kind.dispatchEvent(new Event('change'));
    const lmStudioOk = baseGroup.style.display === 'block'
      && baseInput.readOnly === false
      && baseInput.placeholder.includes('localhost:1234')
      && keyInput.required === false;

    const hasEnabledToggle = Boolean(enabledCheck && enabledCheck.checked === true);
    document.querySelector('[data-action="closeProviderForm"]').click();
    await new Promise(r => setTimeout(r, 50));
    return { geminiOk, openrouterOk, lmStudioOk, hasEnabledToggle };
  })()`);
  const providerEditResult = await evaluate(`(async () => {
    const targetId = ${JSON.stringify(sessionInfo.provId)};
    const btn = [...document.querySelectorAll('[data-action="editProvider"]')].find(el => el.dataset.id === targetId);
    if (!btn) return { hasProviderEdit: false, putSaved: false };
    btn.click();
    await new Promise(r => setTimeout(r, 80));
    const editedName = 'P4ProvEdited-' + ${JSON.stringify(sessionInfo.suffix)};
    document.getElementById('pf-name').value = editedName;
    document.getElementById('provider-form').requestSubmit();
    await new Promise(r => setTimeout(r, 250));
    const providers = await fetch('/api/providers').then(r => r.json());
    const found = providers.find(p => p.id === targetId);
    return { hasProviderEdit: true, putSaved: found?.name === editedName };
  })()`);
  await evaluate(`document.querySelector('#settings-panel [data-page="models"]').click()`);
  await sleep(150);
  const modelUiResult = await evaluate(`(async () => {
    const editBtn = [...document.querySelectorAll('[data-action="editModelProfile"]')].find(el => el.dataset.id === ${JSON.stringify(sessionInfo.modelId)});
    if (!editBtn) return { hasModelEdit: false, hasRefreshBtn: false, hasSearch: false, hasStructuredParams: false, jsonToggleSyncs: false };
    editBtn.click();
    await new Promise(r => setTimeout(r, 180));
    const hasRefreshBtn = document.getElementById('btn-mp-refresh-models') !== null;
    const hasSearch = document.getElementById('mp-model-search')?.style.display !== 'none';
    const tempInput = document.querySelector('.mp-param-input[data-param-key="temperature"]');
    const hasStructuredParams = tempInput !== null;
    let jsonToggleSyncs = false;
    if (tempInput) {
      tempInput.value = '0.65';
      tempInput.dispatchEvent(new Event('input', { bubbles: true }));
      const toggle = document.getElementById('mp-json-toggle');
      toggle.checked = true;
      toggle.dispatchEvent(new Event('change'));
      jsonToggleSyncs = document.getElementById('mp-settings').value.includes('0.65');
    }
    document.querySelector('#model-form-modal [data-action="closeModal"]').click();
    await new Promise(r => setTimeout(r, 50));
    return { hasModelEdit: true, hasRefreshBtn, hasSearch, hasStructuredParams, jsonToggleSyncs };
  })()`);
  const hasModelEdit = modelUiResult.hasModelEdit;
  checks.modelProfileUx = modelUiResult;
  await evaluate(`document.querySelector('#settings-panel [data-page="chat-profiles"]').click()`);
  await sleep(150);
  const hasChatProfileEdit = await evaluate(`document.querySelector('[data-action="editChatProfile"]') !== null`);
  checks.editButtonsPresent = {
    hasProviderEdit: providerEditResult.hasProviderEdit,
    providerPutSaved: providerEditResult.putSaved,
    hasModelEdit,
    hasChatProfileEdit,
  };

  // 10. Settings font_size 변경 → body fontSize 반영 검증 (17px -> 15px 복원)
  await evaluate(`document.querySelector('#settings-panel [data-page="settings"]').click()`);
  await sleep(180);
  checks.fontSizeBinding = await evaluate(`(async () => {
    document.getElementById('set-font-size').value = 'large';
    document.getElementById('btn-save-settings').click();
    await new Promise(r => setTimeout(r, 150));
    const largeSize = getComputedStyle(document.body).fontSize;
    document.getElementById('set-font-size').value = 'medium';
    document.getElementById('btn-save-settings').click();
    await new Promise(r => setTimeout(r, 150));
    const mediumSize = getComputedStyle(document.body).fontSize;
    return { largeSize, mediumSize };
  })()`);

  // 11. 세션 생성·선택 → 동일 WebSocket 인스턴스 & scrollTop 보존 검증 (#settings-panel 9탭 순회)
  await evaluate(`document.getElementById('btn-close-settings-panel').click()`);
  await sleep(120);

  const createdSession = await evaluate(`(async () => {
    const res = await fetch('/api/sessions', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: 'P4 Live WS Session',
        chat_profile_id: ${JSON.stringify(cpRes.id)},
        user_persona_id: ${JSON.stringify(sessionInfo.upId)},
      }),
    });
    return res.json();
  })()`);
  createdIds.sessionId = createdSession.id;

  await evaluate(`(async () => {
    const mod = await import('/js/pages/chat_session.js');
    await mod.loadSessions();
    await mod.selectSession(${JSON.stringify(createdSession.id)});
  })()`);
  await sleep(300);

  const wsBefore = await evaluate(`(() => {
    const messagesEl = document.getElementById('chat-messages');
    const spacer = document.createElement('div');
    spacer.id = 'p4-scroll-probe';
    spacer.style.height = '1400px';
    messagesEl.appendChild(spacer);
    messagesEl.scrollTop = 180;
    window.__wsBeforeRef = window.__wsStats.sockets[window.__wsStats.sockets.length - 1] || null;
    return {
      connected: document.getElementById('ws-status-badge')?.classList.contains('connected') === true,
      title: document.getElementById('chat-session-title')?.textContent || '',
      wsCreated: window.__wsStats.created,
      wsClosed: window.__wsStats.closed,
      scrollTop: messagesEl.scrollTop,
    };
  })()`);

  await evaluate(`document.getElementById('btn-open-settings-header').click()`);
  await sleep(120);
  for (const tab of ['chat-profiles', 'personas', 'user-personas', 'lorebooks', 'worldbooks', 'prompt-order', 'providers', 'models', 'settings']) {
    await evaluate(`document.querySelector('#settings-panel [data-page="${tab}"]').click()`);
    await sleep(90);
  }
  await evaluate(`document.getElementById('btn-close-settings-panel').click()`);
  await sleep(150);

  const wsAfter = await evaluate(`(() => {
    const messagesEl = document.getElementById('chat-messages');
    const currentSocket = window.__wsStats.sockets[window.__wsStats.sockets.length - 1] || null;
    const scrollTop = messagesEl.scrollTop;
    document.getElementById('p4-scroll-probe')?.remove();
    return {
      panelClosed: document.getElementById('settings-panel')?.style.display === 'none',
      connected: document.getElementById('ws-status-badge')?.classList.contains('connected') === true,
      sameSocketInstance: Boolean(window.__wsBeforeRef && currentSocket === window.__wsBeforeRef && currentSocket.readyState === WebSocket.OPEN),
      wsCreatedDelta: window.__wsStats.created - ${wsBefore.wsCreated},
      wsClosedDelta: window.__wsStats.closed - ${wsBefore.wsClosed},
      scrollTopPreserved: scrollTop === ${wsBefore.scrollTop},
      title: document.getElementById('chat-session-title')?.textContent || '',
      hasSwitchProfileBtn: document.getElementById('btn-switch-profile')?.style.display !== 'none',
    };
  })()`);
  checks.wsPreservedAcrossSettingsPanel = { wsBefore, wsAfter };

  // 12. 반응형 검증: <1024px (800x600) 풀스크린 #settings-panel & 모바일 레일 자동 닫힘, <600px (390x844) 0px 오버플로
  await call('Emulation.setDeviceMetricsOverride', {
    width: 800, height: 600, deviceScaleFactor: 1, mobile: false,
  });
  await evaluate(`window.dispatchEvent(new Event('resize'))`);
  await sleep(120);
  await evaluate(`document.getElementById('btn-open-settings-header').click()`);
  await sleep(140);
  const tabletPanel = await evaluate(`(() => {
    const rect = document.querySelector('#settings-panel .settings-panel-dialog').getBoundingClientRect();
    return { fullWidth: Math.round(rect.width) === 800, fullHeight: Math.round(rect.height) === 600 };
  })()`);
  await evaluate(`document.getElementById('btn-close-settings-panel').click()`);
  await sleep(100);
  const mobileDrawer = await evaluate(`(async () => {
    const toggleBtn = document.getElementById('btn-stage-rail-toggle');
    const initialCollapsedAria = toggleBtn.ariaExpanded === 'false';
    toggleBtn.click();
    await new Promise(r => setTimeout(r, 60));
    const rail = document.getElementById('session-rail');
    const openedAria = toggleBtn.ariaExpanded === 'true' && rail.classList.contains('mobile-open');
    const focusInsideRail = rail.contains(document.activeElement);
    document.querySelector('#session-list .session-item')?.click();
    await new Promise(r => setTimeout(r, 150));
    const autoClosed = !rail.classList.contains('mobile-open') && toggleBtn.ariaExpanded === 'false';
    return { initialCollapsedAria, openedAria, focusInsideRail, autoClosed };
  })()`);

  await call('Emulation.setDeviceMetricsOverride', {
    width: 390, height: 844, deviceScaleFactor: 1, mobile: true,
  });
  await evaluate(`window.dispatchEvent(new Event('resize'))`);
  await sleep(120);
  const mobileChatOverflow = await evaluate(`document.documentElement.scrollWidth <= window.innerWidth`);
  await evaluate(`document.getElementById('btn-open-settings-header').click()`);
  await sleep(120);
  await evaluate(`document.querySelector('#settings-panel [data-page="prompt-order"]').click()`);
  await sleep(160);
  const mobilePromptOrderOverflow = await evaluate(`(async () => {
    const select = document.getElementById('po-profile-select');
    select.value = ${JSON.stringify(cpRes.id)};
    select.dispatchEvent(new Event('change', { bubbles: true }));
    await new Promise(r => setTimeout(r, 140));
    return document.documentElement.scrollWidth <= window.innerWidth;
  })()`);
  await evaluate(`document.getElementById('btn-close-settings-panel').click()`);
  await call('Emulation.setDeviceMetricsOverride', {
    width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
  });
  await evaluate(`window.dispatchEvent(new Event('resize'))`);
  await sleep(120);
  checks.responsiveLayout = {
    tabletPanel,
    mobileDrawer,
    mobileChatOverflow,
    mobilePromptOrderOverflow,
  };

  // 13. CRIT-06: 세션 삭제 확인 모달 동작 검증
  checks.sessionDeleteModal = await evaluate(`(async () => {
    const delBtn = document.querySelector('.session-delete-btn');
    delBtn.click();
    await new Promise(r => setTimeout(r, 80));
    const modalOpen = document.getElementById('session-delete-modal') !== null;
    document.getElementById('btn-confirm-delete-session').click();
    await new Promise(r => setTimeout(r, 200));
    const sessions = await fetch('/api/sessions').then(r => r.json());
    return { modalOpen, deletedFromServer: !sessions.some(s => s.id === ${JSON.stringify(createdSession.id)}) };
  })()`);
  if (checks.sessionDeleteModal.deletedFromServer) createdIds.sessionId = '';

  const pass = checks.chatFirstAndLightTheme.noLegacySidebar
    && checks.chatFirstAndLightTheme.threeZonesVisible
    && checks.chatFirstAndLightTheme.zeroEmojiChrome
    && checks.chatFirstAndLightTheme.defaultThemeLight
    && checks.chatFirstAndLightTheme.bgPrimary === '#ffffff'
    && checks.chatFirstAndLightTheme.textPrimary === '#09090b'
    && checks.chatFirstAndLightTheme.accentPrimary === '#09090b'
    && checks.chatFirstAndLightTheme.borderWidth === '1px'
    && checks.chatFirstAndLightTheme.hasAllSixVars
    && checks.chatFirstAndLightTheme.lightBlockTokensDistinct
    && checks.chatFirstAndLightTheme.bodyFontSize === '15px'
    && checks.darkThemeToggle.themeDark
    && checks.darkThemeToggle.bgPrimary === '#09090b'
    && checks.darkThemeToggle.textPrimary === '#fafafa'
    && checks.darkThemeToggle.accentPrimary === '#fafafa'
    && checks.darkThemeToggle.darkBlockTokensDistinct
    && checks.keyboardAndModalTrap.openedByShortcut
    && checks.keyboardAndModalTrap.focusReclaimed
    && checks.keyboardAndModalTrap.closedByEsc
    && checks.keyboardAndModalTrap.restoredToTrigger
    && checks.keyboardAndModalTrap.chatModalOpened
    && checks.keyboardAndModalTrap.noZIndexInversion
    && checks.keyboardAndModalTrap.chatModalClosedByEsc
    && checks.settingsPanelDialog.isOpen
    && checks.settingsPanelDialog.roleDialog
    && checks.settingsPanelDialog.ariaModal
    && checks.settingsPanelDialog.singleTablist
    && checks.settingsPanelDialog.allNineTabs
    && checks.apiErrorDetails.rejected
    && checks.apiErrorDetails.hasFieldDetail
    && checks.manualPersonaCreate.created
    && checks.userPersonaReset.hadIdOnEdit
    && checks.userPersonaReset.clearedOnReset
    && checks.promptOrderControls.sysLocked
    && checks.promptOrderControls.inputLocked
    && checks.promptOrderControls.optionalUnlocked
    && checks.promptOrderControls.hasResetBtn
    && checks.editButtonsPresent.hasProviderEdit
    && checks.editButtonsPresent.providerPutSaved
    && checks.editButtonsPresent.hasModelEdit
    && checks.editButtonsPresent.hasChatProfileEdit
    && checks.providerDynamicForm.geminiOk
    && checks.providerDynamicForm.openrouterOk
    && checks.providerDynamicForm.lmStudioOk
    && checks.providerDynamicForm.hasEnabledToggle
    && checks.modelProfileUx.hasRefreshBtn
    && checks.modelProfileUx.hasSearch
    && checks.modelProfileUx.hasStructuredParams
    && checks.modelProfileUx.jsonToggleSyncs
    && checks.fontSizeBinding.largeSize === '17px'
    && checks.fontSizeBinding.mediumSize === '15px'
    && checks.wsPreservedAcrossSettingsPanel.wsBefore.connected
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.panelClosed
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.connected
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.sameSocketInstance
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.wsCreatedDelta === 0
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.wsClosedDelta === 0
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.scrollTopPreserved
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.title === 'P4 Live WS Session'
    && checks.wsPreservedAcrossSettingsPanel.wsAfter.hasSwitchProfileBtn
    && checks.responsiveLayout.tabletPanel.fullWidth
    && checks.responsiveLayout.tabletPanel.fullHeight
    && checks.responsiveLayout.mobileDrawer.initialCollapsedAria
    && checks.responsiveLayout.mobileDrawer.openedAria
    && checks.responsiveLayout.mobileDrawer.focusInsideRail
    && checks.responsiveLayout.mobileDrawer.autoClosed
    && checks.responsiveLayout.mobileChatOverflow
    && checks.responsiveLayout.mobilePromptOrderOverflow
    && checks.sessionDeleteModal.modalOpen
    && checks.sessionDeleteModal.deletedFromServer
    && runtimeErrors.length === 0;

  console.log(JSON.stringify({ checks, runtimeErrors: runtimeErrors.length, pass }, null, 2));
  if (!pass) process.exitCode = 1;
} finally {
  // 생성한 테스트 픽스처 정리
  try {
    await evaluate(`(async () => {
      const del = async (path) => { try { await fetch('/api' + path, { method: 'DELETE' }); } catch {} };
      const ids = ${JSON.stringify(createdIds)};
      if (ids.sessionId) await del('/sessions/' + ids.sessionId);
      if (ids.chatProfileId) await del('/chat-profiles/' + ids.chatProfileId);
      if (ids.personaId) await del('/personas/' + ids.personaId);
      if (ids.userPersonaId) await del('/user-personas/' + ids.userPersonaId);
      if (ids.modelProfileId) await del('/model-profiles/' + ids.modelProfileId);
      if (ids.providerId) await del('/providers/' + ids.providerId);
    })()`);
  } catch { /* teardown best-effort */ }
  mockLmServer.close();
  socket.close();
}
