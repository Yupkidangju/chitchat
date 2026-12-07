// scripts/verify_spa_lifecycle.mjs
// Phase 4 (FD-13): Chat-First 워크스페이스 + #settings-panel 9개 관리 탭 생명주기 및 포커스 복원 검증

import http from 'node:http';

const visits = Number(process.argv[2] || 1);
if (![1, 2, 10].includes(visits)) throw new Error('visits must be 1, 2, or 10');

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
socket.onmessage = event => {
  const message = JSON.parse(event.data);
  if (message.id) {
    const waiter = pending.get(message.id);
    if (!waiter) return;
    pending.delete(message.id);
    if (message.error) waiter.reject(message.error);
    else waiter.resolve(message.result);
  } else if (
    message.method === 'Runtime.exceptionThrown'
    || (message.method === 'Log.entryAdded' && message.params.entry.level === 'error')
  ) {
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

await call('Runtime.enable');
await call('Log.enable');
await call('Page.enable');
await call('Emulation.setDeviceMetricsOverride', {
  width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
});
await call('Page.navigate', { url: appUrl });
await sleep(700);

// 필요한 최소 픽스처가 없으면 로컬 mock LM Studio /v1/models로 캐시 후 API로 자동 준비
const mockLmServer = http.createServer((req, res) => {
  res.writeHead(200, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ data: [{ id: 'mock-model', object: 'model' }] }));
});
await new Promise(resolve => mockLmServer.listen(0, '127.0.0.1', resolve));
const mockLmBaseUrl = `http://127.0.0.1:${mockLmServer.address().port}/v1`;

await evaluate(`(async () => {
  const api = async (path, method = 'GET', body = null) => {
    const res = await fetch('/api' + path, body
      ? { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : { method });
    if (!res.ok) throw new Error(method + ' ' + path + ' -> ' + res.status + ' ' + await res.text());
    return res.json();
  };
  let models = await api('/model-profiles');
  if (!models.length) {
    const p = await api('/providers', 'POST', { name: 'LifeMockProv-' + Date.now(), provider_kind: 'lm_studio', base_url: ${JSON.stringify(mockLmBaseUrl)}, timeout_seconds: 60 });
    await api('/providers/' + p.id + '/test', 'POST', {});
    await api('/providers/' + p.id + '/fetch-models', 'POST', {});
    const cached = await api('/providers/' + p.id + '/models');
    const m = await api('/model-profiles', 'POST', {
      name: 'LifeModel', provider_profile_id: p.id,
      model_id: cached[0].model_id, settings_json: '{}',
    });
    models = [m];
  }
  let personas = await api('/personas');
  if (!personas.length) {
    const sampleJson = {
      schema_version: '1.0',
      generation_summary: { input_vibe: 'test', interpretation: 'test', realism_level: 'grounded', core_tension: 'tension' },
      fixed_canon: {
        identity: { name: 'LifeChar', age: '25', gender: 'F', birthday: '', cultural_context: '', current_location: '', occupation: 'Writer', education: '' },
        appearance: { height: '', build: '', face_impression: '', hair: '', eyes: '', clothing_style: '', notable_details: '', usual_posture: '', voice: '' },
        living: { housing: '', financial_situation: '', family_structure: '', daily_routine: '', frequent_places: '', important_possessions: '', current_life_problem: '', recent_life_change: '' },
        skills: { main_skills: '', secondary_skills: '', hobbies: '', private_interests: '', weak_areas: '', things_avoided: '' },
      },
      core_dynamic: { core_wants: ['w'], core_needs: ['n'], core_fears: ['f'], core_tension: 't', self_concept: { i_am: 'a', i_am_not: 'b' }, self_lie: '', hidden_truth: '' },
      social_model: { general_style: { strangers: '', friends: '', authority: '' }, user_represents: '', wants_from_user: '', fears_from_user: '', hides_from_user: '', tests_user: '', trust_builders: '', trust_breakers: '', relationship_state: { trust: 30, familiarity: 20, emotional_reliance: 10, comfort_with_silence: 30, willingness_to_initiate: 25, fear_of_rejection: 40, boundary_sensitivity: 50, topic_comfort: {}, repair_ability: 40 } },
      behavior_rules: { when_uncertain: '', when_praised: '', when_criticized: '', when_ignored: '', when_user_is_kind: '', when_user_is_too_direct: '', when_asked_personal: '', when_talking_hobbies: '', when_feeling_safe: '', when_overwhelmed: '', when_relationship_improves: '', when_trust_damaged: '' },
      habits: { speech: { rhythm: '', common_phrases: [], verbal_tics: '', when_embarrassed: '', when_defensive: '', when_hiding_happiness: '' }, body_language: { nervous_habits: '', comfort_habits: '', avoidance_habits: '', signs_of_trust: '', signs_of_discomfort: '', signs_of_hidden_happiness: '', signs_of_attachment: '' }, everyday: { mundane_inconvenience: '', small_comfort_ritual: '', private_preference: '', social_blind_spot: '', better_than_admitted: '', worse_than_believed: '', favorite_object: '', least_favorite_task: '' } },
      emotional_dynamics: { default_baseline: 'neutral', escalation: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' }, recovery: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' }, trust_growth: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' }, trust_damage: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' } },
      memory_policy: { store_triggers: [], effect_mappings: {}, retrieval_priorities: [] },
      response_rules: { pre_inference_checks: [], behavior_rules: [] },
      coherence_report: { checked_areas: {}, detected_contradictions: [], repairs_applied: [], productive_tensions: [], final_notes: [] },
    };
    const p = await api('/personas', 'POST', { name: 'LifeChar', persona_json: sampleJson, enabled: true });
    personas = [p];
  }
  let userPersonas = await api('/user-personas');
  if (!userPersonas.length) {
    await api('/user-personas', 'POST', { name: 'LifeUser', description: 'desc', speaking_style: '', boundaries: '' });
  }
  let lorebooks = await api('/lorebooks');
  if (!lorebooks.length) {
    const lb = await api('/lorebooks', 'POST', { name: 'LifeLB', description: 'desc' });
    await api('/lorebooks/' + lb.id + '/entries', 'POST', { title: 'Lore1', activation_keys: ['key1'], content: 'content1', priority: 100, enabled: true });
  } else {
    const entries = await api('/lorebooks/' + lorebooks[0].id + '/entries');
    if (!entries.length) {
      await api('/lorebooks/' + lorebooks[0].id + '/entries', 'POST', { title: 'Lore1', activation_keys: ['key1'], content: 'content1', priority: 100, enabled: true });
    }
  }
  let worldbooks = await api('/worldbooks');
  if (!worldbooks.length) {
    const wb = await api('/worldbooks', 'POST', { name: 'LifeWB', description: 'desc' });
    await api('/worldbooks/' + wb.id + '/entries', 'POST', { title: 'World1', category: 'history', content: 'content1', priority: 100, enabled: true });
  } else {
    const entries = await api('/worldbooks/' + worldbooks[0].id + '/entries');
    if (!entries.length) {
      await api('/worldbooks/' + worldbooks[0].id + '/entries', 'POST', { title: 'World1', category: 'history', content: 'content1', priority: 100, enabled: true });
    }
  }
  let chatProfiles = await api('/chat-profiles');
  if (!chatProfiles.length) {
    const defaultOrder = JSON.stringify([
      { kind: 'system_base', enabled: true, order_index: 0 },
      { kind: 'ai_persona', enabled: true, order_index: 10 },
      { kind: 'worldbook', enabled: true, order_index: 20 },
      { kind: 'lorebook', enabled: true, order_index: 30 },
      { kind: 'user_persona', enabled: true, order_index: 40 },
      { kind: 'chat_history', enabled: true, order_index: 50 },
      { kind: 'current_input', enabled: true, order_index: 60 },
    ]);
    await api('/chat-profiles', 'POST', {
      name: 'LifeChatProfile', model_profile_id: models[0].id,
      ai_persona_ids: [personas[0].id], lorebook_ids: [], worldbook_ids: [],
      prompt_order_json: defaultOrder, system_base: 'sys',
    });
  }
  return true;
})()`);

await evaluate(`(() => {
  window.__lifecycleCalls = [];
  const original = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    window.__lifecycleCalls.push({
      path: new URL(url, location.href).pathname,
      method: (init.method || 'GET').toUpperCase(),
    });
    return original(input, init);
  };
  return true;
})()`);

async function ensureSettingsPanel(open) {
  await evaluate(`(() => {
    const panel = document.getElementById('settings-panel');
    const isOpen = panel && panel.style.display !== 'none';
    if (${open} && !isOpen) document.getElementById('btn-open-settings-header').click();
    if (!${open} && isOpen) document.getElementById('btn-close-settings-panel').click();
  })()`);
  await sleep(120);
}

async function navigateTab(page) {
  await ensureSettingsPanel(true);
  await evaluate(`document.querySelector('#settings-panel [data-page="${page}"]').click()`);
  await sleep(110);
}

async function roundTripTab(page) {
  const away = page === 'settings' ? 'providers' : 'settings';
  for (let index = 0; index < visits; index += 1) {
    await navigateTab(page);
    await navigateTab(away);
  }
  await navigateTab(page);
}

const clearCalls = () => evaluate('window.__lifecycleCalls.length = 0');
const results = {};

// 1. Chat-First 워크스페이스 (설정 패널 닫힌 상태)
await ensureSettingsPanel(false);
await clearCalls();
results.chat = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-new-session');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 160));
  const pass = document.querySelector('#session-modal')?.style.display !== 'none'
    && document.activeElement.id === 'ns-title'
    && window.__lifecycleCalls.filter(x => x.path === '/api/chat-profiles').length === 1
    && window.__lifecycleCalls.filter(x => x.path === '/api/user-personas').length === 1;
  document.querySelector('#btn-cancel-session').click(); await new Promise(r => setTimeout(r, 30));
  return pass && document.activeElement === opener;
})()`);

// 2~10. #settings-panel 내 9개 관리 탭 생명주기 및 중첩 모달 포커스 복원
await roundTripTab('providers');
await clearCalls();
results.providers = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-add-provider');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 60));
  const pass = document.querySelector('#provider-form-modal').style.display === 'flex'
    && document.getElementById('settings-panel').style.display === 'flex'
    && document.activeElement.id === 'pf-name' && window.__lifecycleCalls.length === 0;
  document.querySelector('[data-action="closeProviderForm"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('models');
await clearCalls();
results.models = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-add-model-profile');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 100));
  const pass = document.querySelector('#model-form-modal').style.display === 'flex'
    && document.activeElement.id === 'mp-name'
    && window.__lifecycleCalls.filter(x => x.path === '/api/providers').length === 1;
  document.querySelector('#model-form-modal [data-action="closeModal"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('personas');
await clearCalls();
results.personas = await evaluate(`(async () => {
  const opener = document.querySelector('button[data-action="showPersonaEditModal"]');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 120));
  const expected = '/api/personas/' + opener.dataset.id;
  const pass = document.querySelector('#persona-edit-modal').style.display === 'flex'
    && document.activeElement.id === 'pe-name'
    && window.__lifecycleCalls.filter(x => x.path === expected).length === 1;
  document.querySelector('#persona-edit-modal [data-action="closeModal"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('user-personas');
await clearCalls();
results.userPersonas = await evaluate(`(() => {
  const opener = [...document.querySelectorAll('#up-list button')].find(button => button.textContent === '편집');
  opener.focus(); opener.click();
  return window.__lifecycleCalls.length === 0 && document.activeElement.id === 'up-name';
})()`);

await roundTripTab('lorebooks');
await clearCalls();
results.lorebooks = await evaluate(`(async () => {
  document.querySelector('[data-action="showLoreEntries"]').click();
  await new Promise(r => setTimeout(r, 90));
  const listOnce = window.__lifecycleCalls.filter(x => x.path.endsWith('/entries')).length === 1;
  window.__lifecycleCalls.length = 0;
  const opener = document.querySelector('[data-action="showLoreEntryEditModal"]');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 100));
  const pass = listOnce
    && window.__lifecycleCalls.filter(x => x.path.includes('/lorebooks/entries/')).length === 1
    && document.querySelector('#lb-modal').style.display === 'flex'
    && document.activeElement.id === 'le-edit-title';
  document.querySelector('#lb-modal [data-action="closeModal"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('worldbooks');
await clearCalls();
results.worldbooks = await evaluate(`(async () => {
  document.querySelector('[data-action="showWorldEntries"]').click();
  await new Promise(r => setTimeout(r, 90));
  const listOnce = window.__lifecycleCalls.filter(x => x.path.endsWith('/entries')).length === 1;
  window.__lifecycleCalls.length = 0;
  const opener = document.querySelector('[data-action="showWorldEntryEditModal"]');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 100));
  const pass = listOnce
    && window.__lifecycleCalls.filter(x => x.path.includes('/worldbooks/entries/')).length === 1
    && document.querySelector('#wb-modal').style.display === 'flex'
    && document.activeElement.id === 'we-edit-title';
  document.querySelector('#wb-modal [data-action="closeModal"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('chat-profiles');
await clearCalls();
results.chatProfiles = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-add-chat-profile');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 120));
  const paths = ['/api/model-profiles', '/api/personas', '/api/lorebooks', '/api/worldbooks'];
  const pass = paths.every(path => window.__lifecycleCalls.filter(x => x.path === path).length === 1)
    && document.querySelector('#cp-form-modal').style.display === 'flex'
    && document.activeElement.id === 'cp-name';
  document.querySelector('#cp-form-modal [data-action="closeModal"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTripTab('prompt-order');
await clearCalls();
results.promptOrder = await evaluate(`(async () => {
  const select = document.querySelector('#po-profile-select');
  select.focus(); select.value = select.options[1].value;
  select.dispatchEvent(new Event('change', { bubbles: true }));
  await new Promise(r => setTimeout(r, 90));
  return window.__lifecycleCalls.filter(x => x.path === '/api/chat-profiles').length === 1
    && document.activeElement === select;
})()`);

await roundTripTab('settings');
await clearCalls();
results.settings = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-save-settings');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 90));
  return window.__lifecycleCalls.filter(x => x.path === '/api/settings' && x.method === 'PUT').length === 1
    && document.activeElement === opener;
})()`);

mockLmServer.close();
const pass = Object.values(results).every(Boolean) && runtimeErrors.length === 0;
console.log(JSON.stringify({ visits, results, runtimeErrors: runtimeErrors.length, pass }));
socket.close();
if (!pass) process.exitCode = 1;
