// frontend/js/store.js
// [v1.1.1] Pub-Sub 패턴 중앙 상태 관리자

const _state = {
  currentSessionId: null,
  currentPage: 'chat',
  settingsTab: 'chat-profiles',
  settingsPanelOpen: false,
  isStreaming: false,
  theme: 'light',
  fontSize: 'medium',
  defaultProviderId: '',
  vibeOutputLanguage: 'ko',
  hasProviders: null,
};

const _subscribers = {};

export function getState(key) {
  return _state[key];
}

export function setState(key, value) {
  const prev = _state[key];
  _state[key] = value;
  if (_subscribers[key]) {
    for (const fn of _subscribers[key]) {
      fn(value, prev);
    }
  }
}

export function subscribe(key, callback) {
  if (!_subscribers[key]) _subscribers[key] = new Set();
  _subscribers[key].add(callback);
  return () => _subscribers[key].delete(callback);
}
