const debugPort = process.env.CHITCHAT_CDP_PORT || '9223';
const appUrl = process.env.CHITCHAT_VERIFY_URL || 'http://127.0.0.1:8000';
const responseDelayMs = 500;
const awayDelayMs = 10;

const cases = [
  { page: 'chat', primaryPath: '/api/sessions', sourceDom: '#chat-messages' },
  { page: 'providers', primaryPath: '/api/providers', sourceDom: '#provider-list' },
  { page: 'models', primaryPath: '/api/model-profiles', sourceDom: '#model-profile-list' },
  { page: 'personas', primaryPath: '/api/personas', sourceDom: '#persona-list' },
  { page: 'user-personas', primaryPath: '/api/user-personas', sourceDom: '#up-list' },
  { page: 'lorebooks', primaryPath: '/api/lorebooks', sourceDom: '#lorebook-list' },
  { page: 'worldbooks', primaryPath: '/api/worldbooks', sourceDom: '#worldbook-list' },
  { page: 'chat-profiles', primaryPath: '/api/chat-profiles', sourceDom: '#chat-profile-list' },
  { page: 'prompt-order', primaryPath: '/api/chat-profiles', sourceDom: '#po-profile-select' },
  { page: 'settings', primaryPath: '/api/settings', sourceDom: '#settings-content', away: 'personas' },
];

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
  window.__rapid = { path: '', remaining: 0, started: 0, aborted: 0, completed: 0, calls: [] };
  const original = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    const path = new URL(url, location.href).pathname;
    window.__rapid.calls.push({ path, method: (init.method || 'GET').toUpperCase() });
    if (path !== window.__rapid.path || window.__rapid.remaining <= 0) return original(input, init);
    const state = window.__rapid;
    state.remaining -= 1;
    state.started += 1;
    return new Promise((resolve, reject) => {
      const abort = () => {
        clearTimeout(timer);
        state.aborted += 1;
        reject(new DOMException('Route navigation aborted', 'AbortError'));
      };
      const timer = setTimeout(() => {
        init.signal?.removeEventListener('abort', abort);
        state.completed += 1;
        resolve(original(input, init));
      }, ${responseDelayMs});
      if (init.signal?.aborted) abort();
      else init.signal?.addEventListener('abort', abort, { once: true });
    });
  };
  return true;
})()`);

async function navigate(page) {
  await evaluate(`document.querySelector('[data-page="${page}"]').click()`);
}

const results = [];
for (const fixture of cases) {
  const away = fixture.away || 'settings';
  const destinationDom = away === 'settings' ? '#settings-content' : '#persona-list';
  await navigate(away);
  await sleep(120);
  const errorBaseline = runtimeErrors.length;
  await evaluate(`Object.assign(window.__rapid, {
    path: ${JSON.stringify(fixture.primaryPath)}, remaining: 1, started: 0, aborted: 0,
    completed: 0, calls: [],
  })`);
  await navigate(fixture.page);
  await sleep(awayDelayMs);
  await navigate(away);
  await sleep(responseDelayMs + 180);

  const observed = await evaluate(`(() => {
    const destination = document.querySelector('[data-page="${away}"]');
    const destinationDom = ${JSON.stringify(destinationDom)};
    const sourceDom = ${JSON.stringify(fixture.sourceDom)};
    return {
      activeNav: destination?.classList.contains('active') === true,
      destinationDom: document.querySelector(destinationDom) !== null,
      staleDom: document.querySelector(sourceDom) !== null,
      started: window.__rapid.started,
      aborted: window.__rapid.aborted,
      completed: window.__rapid.completed,
      staleSideEffects: window.__rapid.completed,
    };
  })()`);
  const caseErrors = runtimeErrors.length - errorBaseline;
  const pass = observed.activeNav && observed.destinationDom && !observed.staleDom
    && observed.started === 1 && observed.aborted === 1 && observed.completed === 0
    && observed.staleSideEffects === 0 && caseErrors === 0;
  results.push({ page: fixture.page, away, ...observed, runtimeErrors: caseErrors, pass });
}

const pass = results.every(result => result.pass);
console.log(JSON.stringify({ responseDelayMs, awayDelayMs, results, pass }));
socket.close();
if (!pass) process.exitCode = 1;
