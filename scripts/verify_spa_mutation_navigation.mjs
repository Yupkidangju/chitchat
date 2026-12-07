// scripts/verify_spa_mutation_navigation.mjs
// Phase 4 (FD-13): #settings-panel 탭 이동 중 UserPersona/Settings durable mutation 검증

const debugPort = process.env.CHITCHAT_CDP_PORT || '9223';
const appUrl = process.env.CHITCHAT_VERIFY_URL || 'http://127.0.0.1:8000';
const responseDelayMs = 500;
const awayDelayMs = 10;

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

// #settings-panel 오픈
await evaluate(`document.getElementById('btn-open-settings-header').click()`);
await sleep(150);

const fixturePrefix = `phase4-mut-${Date.now()}`;
const basePersona = await evaluate(`fetch('/api/user-personas', {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ name: '${fixturePrefix}-base', description: 'base' }),
}).then(response => response.json())`);

await evaluate(`(() => {
  window.__mutation = {
    path: '', method: '', remaining: 0, started: 0, aborted: 0,
    completed: 0, signalAttached: false,
  };
  const original = window.fetch.bind(window);
  window.__fixtureFetch = original;
  window.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    const path = new URL(url, location.href).pathname;
    const method = (init.method || 'GET').toUpperCase();
    const state = window.__mutation;
    if (path !== state.path || method !== state.method || state.remaining <= 0) {
      return original(input, init);
    }
    state.remaining -= 1;
    state.started += 1;
    state.signalAttached = Boolean(init.signal);
    return new Promise((resolve, reject) => {
      const abort = () => {
        clearTimeout(timer);
        state.aborted += 1;
        reject(new DOMException('Route navigation aborted', 'AbortError'));
      };
      const timer = setTimeout(async () => {
        init.signal?.removeEventListener('abort', abort);
        try {
          const response = await original(input, init);
          state.completed += 1;
          resolve(response);
        } catch (error) {
          reject(error);
        }
      }, ${responseDelayMs});
      if (init.signal?.aborted) abort();
      else init.signal?.addEventListener('abort', abort, { once: true });
    });
  };
  return true;
})()`);

async function navigate(page) {
  await evaluate(`document.querySelector('#settings-panel [data-page="${page}"]').click()`);
  await sleep(120);
}

async function prepare(path, method) {
  await evaluate(`(() => {
    document.getElementById('toast-container')?.replaceChildren();
    Object.assign(window.__mutation, {
      path: ${JSON.stringify(path)}, method: ${JSON.stringify(method)}, remaining: 1,
      started: 0, aborted: 0, completed: 0, signalAttached: false,
    });
  })()`);
}

async function observe(destination, destinationDom, errorBaseline) {
  await sleep(responseDelayMs + 180);
  return evaluate(`(async () => {
    const durable = window.__mutation;
    const abortToasts = [...document.querySelectorAll('.toast')]
      .filter(toast => /Abort|aborted|취소|실패/.test(toast.textContent)).length;
    return {
      activeNav: document.querySelector('#settings-panel [data-page="${destination}"]')?.classList.contains('active') === true,
      destinationDom: document.querySelector('#settings-panel-content ' + ${JSON.stringify(destinationDom)}) !== null,
      started: durable.started, aborted: durable.aborted, completed: durable.completed,
      signalAttached: durable.signalAttached, abortToasts,
      runtimeErrors: ${runtimeErrors.length} - ${errorBaseline},
    };
  })()`);
}

const results = [];

await navigate('user-personas');
await prepare('/api/user-personas', 'POST');
let errorBaseline = runtimeErrors.length;
await evaluate(`(() => {
  document.querySelector('#up-name').value = '${fixturePrefix}-created';
  document.querySelector('#up-description').value = 'created';
  document.querySelector('#up-form').requestSubmit();
})()`);
await sleep(awayDelayMs); await navigate('settings');
let observed = await observe('settings', '#settings-content', errorBaseline);
let durableOutcome = await evaluate(`window.__fixtureFetch('/api/user-personas').then(r => r.json()).then(rows => rows.some(row => row.name === '${fixturePrefix}-created'))`);
results.push({ name: 'create', ...observed, durableOutcome });

await navigate('user-personas');
await prepare(`/api/user-personas/${basePersona.id}`, 'PUT');
errorBaseline = runtimeErrors.length;
await evaluate(`(() => {
  const rows = [...document.querySelectorAll('#up-list .list-row')];
  const row = rows.find(item => item.textContent.includes('${fixturePrefix}-updated'))
    || rows.find(item => item.textContent.includes('${fixturePrefix}-base'));
  const edit = [...row.querySelectorAll('button')].find(button => button.textContent === '편집');
  edit.click(); document.querySelector('#up-name').value = '${fixturePrefix}-updated';
  document.querySelector('#up-form').requestSubmit();
})()`);
await sleep(awayDelayMs); await navigate('settings');
observed = await observe('settings', '#settings-content', errorBaseline);
durableOutcome = await evaluate(`window.__fixtureFetch('/api/user-personas').then(r => r.json()).then(rows => rows.some(row => row.id === '${basePersona.id}' && row.name === '${fixturePrefix}-updated'))`);
results.push({ name: 'update', ...observed, durableOutcome });

await navigate('user-personas');
await prepare(`/api/user-personas/${basePersona.id}`, 'DELETE');
errorBaseline = runtimeErrors.length;
await evaluate(`(() => {
  window.confirm = () => true;
  const rows = [...document.querySelectorAll('#up-list .list-row')];
  const row = rows.find(item => item.textContent.includes('${fixturePrefix}-updated'))
    || rows.find(item => item.textContent.includes('${fixturePrefix}-base'));
  [...row.querySelectorAll('button')].find(button => button.textContent === '삭제').click();
})()`);
await sleep(awayDelayMs); await navigate('settings');
observed = await observe('settings', '#settings-content', errorBaseline);
durableOutcome = await evaluate(`window.__fixtureFetch('/api/user-personas').then(r => r.json()).then(rows => !rows.some(row => row.id === '${basePersona.id}'))`);
results.push({ name: 'delete', ...observed, durableOutcome });

await navigate('settings');
await prepare('/api/settings', 'PUT');
errorBaseline = runtimeErrors.length;
await evaluate(`(() => {
  document.querySelector('#set-theme').value = 'dark';
  document.querySelector('#btn-save-settings').click();
})()`);
await sleep(awayDelayMs); await navigate('personas');
observed = await observe('personas', '#persona-list', errorBaseline);
durableOutcome = await evaluate(`window.__fixtureFetch('/api/settings').then(r => r.json()).then(settings => settings.theme === 'dark')`);
results.push({ name: 'settings-save', ...observed, durableOutcome });

await evaluate(`window.__fixtureFetch('/api/settings', {
  method: 'PUT', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ theme: 'dark' }),
}).then(response => response.json())`);
await navigate('settings');
await prepare('/api/settings/reset', 'POST');
errorBaseline = runtimeErrors.length;
await evaluate(`(() => {
  window.confirm = () => true;
  document.querySelector('#btn-reset-settings').click();
})()`);
await sleep(awayDelayMs); await navigate('personas');
observed = await observe('personas', '#persona-list', errorBaseline);
durableOutcome = await evaluate(`window.__fixtureFetch('/api/settings').then(r => r.json()).then(settings => settings.theme === 'light')`);
results.push({ name: 'settings-reset', ...observed, durableOutcome });

for (const result of results) {
  result.pass = result.activeNav && result.destinationDom
    && result.started === 1 && result.aborted === 0 && result.completed === 1
    && result.signalAttached === false && result.abortToasts === 0
    && result.runtimeErrors === 0 && result.durableOutcome === true;
}
const pass = results.every(result => result.pass);
console.log(JSON.stringify({ responseDelayMs, awayDelayMs, results, pass }));
socket.close();
if (!pass) process.exitCode = 1;
