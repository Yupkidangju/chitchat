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
await call('Page.navigate', { url: appUrl });
await sleep(700);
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

async function navigate(page) {
  await evaluate(`document.querySelector('[data-page="${page}"]').click()`);
  await sleep(100);
}

async function roundTrip(page) {
  const away = page === 'settings' ? 'chat' : 'settings';
  for (let index = 0; index < visits; index += 1) {
    await navigate(page);
    await navigate(away);
  }
  await navigate(page);
}

const clearCalls = () => evaluate('window.__lifecycleCalls.length = 0');
const results = {};

await roundTrip('chat');
await clearCalls();
results.chat = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-new-session');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 160));
  const pass = document.querySelector('#session-modal')?.style.display === 'flex'
    && document.activeElement.id === 'ns-title'
    && window.__lifecycleCalls.filter(x => x.path === '/api/chat-profiles').length === 1
    && window.__lifecycleCalls.filter(x => x.path === '/api/user-personas').length === 1;
  document.querySelector('#btn-cancel-session').click(); await new Promise(r => setTimeout(r, 30));
  return pass && document.activeElement === opener;
})()`);

await roundTrip('providers');
await clearCalls();
results.providers = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-add-provider');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 60));
  const pass = document.querySelector('#provider-form-modal').style.display === 'flex'
    && document.activeElement.id === 'pf-name' && window.__lifecycleCalls.length === 0;
  document.querySelector('[data-action="closeProviderForm"]').click(); await new Promise(r => setTimeout(r, 20));
  return pass && document.activeElement === opener;
})()`);

await roundTrip('models');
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

await roundTrip('personas');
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

await roundTrip('user-personas');
await clearCalls();
results.userPersonas = await evaluate(`(() => {
  const opener = [...document.querySelectorAll('#up-list button')].find(button => button.textContent === '편집');
  opener.focus(); opener.click();
  return window.__lifecycleCalls.length === 0 && document.activeElement.id === 'up-name';
})()`);

await roundTrip('lorebooks');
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

await roundTrip('worldbooks');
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

await roundTrip('chat-profiles');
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

await roundTrip('prompt-order');
await clearCalls();
results.promptOrder = await evaluate(`(async () => {
  const select = document.querySelector('#po-profile-select');
  select.focus(); select.value = select.options[1].value;
  select.dispatchEvent(new Event('change', { bubbles: true }));
  await new Promise(r => setTimeout(r, 90));
  return window.__lifecycleCalls.filter(x => x.path === '/api/chat-profiles').length === 1
    && document.activeElement === select;
})()`);

await roundTrip('settings');
await clearCalls();
results.settings = await evaluate(`(async () => {
  const opener = document.querySelector('#btn-save-settings');
  opener.focus(); opener.click(); await new Promise(r => setTimeout(r, 90));
  return window.__lifecycleCalls.filter(x => x.path === '/api/settings' && x.method === 'PUT').length === 1
    && document.activeElement === opener;
})()`);

const pass = Object.values(results).every(Boolean) && runtimeErrors.length === 0;
console.log(JSON.stringify({ visits, results, runtimeErrors: runtimeErrors.length, pass }));
socket.close();
if (!pass) process.exitCode = 1;
