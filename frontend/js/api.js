// frontend/js/api.js
// [v1.0.0] API 클라이언트 유틸리티
//
// 백엔드 REST API와 WebSocket 통신을 위한 공통 함수를 제공한다.

export const API_BASE = '/api';

async function apiError(res) {
  const body = await res.json().catch(() => ({}));
  const base = body?.error?.message || body?.detail || `HTTP ${res.status}`;
  const details = Array.isArray(body?.error?.details)
    ? body.error.details
      .map(item => {
        if (typeof item === 'string') return item;
        const field = item?.field ? String(item.field) : '';
        const msg = item?.message ? String(item.message) : '';
        return field && msg ? `${field}: ${msg}` : (msg || field);
      })
      .filter(Boolean)
    : [];
  const message = details.length > 0 ? `${base} (${details.join(' / ')})` : base;
  const err = new Error(message);
  err.status = res.status;
  err.code = body?.error?.code || null;
  err.details = details;
  return err;
}

/**
 * GET 요청을 보낸다.
 * @param {string} path - API 경로 (예: '/providers')
 * @returns {Promise<any>} JSON 응답
 */
function fetchOptions(options = {}, defaults = {}) {
  return options.signal ? { ...defaults, signal: options.signal } : defaults;
}

export async function apiGet(path, { signal } = {}) {
  const res = await fetch(`${API_BASE}${path}`, fetchOptions({ signal }));
  if (!res.ok) {
    throw await apiError(res);
  }
  return res.json();
}

/**
 * POST 요청을 보낸다.
 * @param {string} path - API 경로
 * @param {object} body - 요청 본문
 * @returns {Promise<any>} JSON 응답
 */
export async function apiPost(path, body, { signal } = {}) {
  const res = await fetch(`${API_BASE}${path}`, fetchOptions({ signal }, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }));
  if (!res.ok) {
    throw await apiError(res);
  }
  return res.json();
}

/**
 * PUT 요청을 보낸다.
 */
export async function apiPut(path, body, { signal } = {}) {
  const res = await fetch(`${API_BASE}${path}`, fetchOptions({ signal }, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }));
  if (!res.ok) {
    throw await apiError(res);
  }
  return res.json();
}

/**
 * PATCH 요청을 보낸다.
 */
export async function apiPatch(path, body, { signal } = {}) {
  const res = await fetch(`${API_BASE}${path}`, fetchOptions({ signal }, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }));
  if (!res.ok) {
    throw await apiError(res);
  }
  return res.json();
}

/**
 * DELETE 요청을 보낸다.
 */
export async function apiDelete(path, { signal } = {}) {
  const res = await fetch(
    `${API_BASE}${path}`, fetchOptions({ signal }, { method: 'DELETE' }),
  );
  if (!res.ok) {
    throw await apiError(res);
  }
  return res.json();
}

/**
 * HTML 특수문자를 이스케이프한다.
 * [v1.0.0] providers.js에서 전역 모듈로 이동 (교훈 12번)
 * @param {string} str
 * @returns {string}
 */
export function escapeHtml(str) {
  const el = document.createElement('span');
  el.textContent = str;
  return el.innerHTML;
}

/** 외부 Provider 모델을 HTML attribute 조립 없이 안전하게 option으로 만든다. */
export function populateModelSelect(select, models, emptyLabel = '모델 없음') {
  const options = [];
  if (!models.length) {
    const option = document.createElement('option');
    option.value = '';
    option.textContent = emptyLabel;
    options.push(option);
  } else {
    for (const model of models) {
      const option = document.createElement('option');
      option.value = String(model.model_id || '');
      option.textContent = String(model.display_name || model.model_id || '');
      options.push(option);
    }
  }
  select.replaceChildren(...options);
}

/**
 * [v1.0.0] 토스트 알림을 표시한다.
 * 타입별 색상(success, error, info, warning)으로 구분하며,
 * 3초 후 자동으로 사라진다.
 * @param {string} message - 알림 메시지
 * @param {'success'|'error'|'info'|'warning'} type - 알림 타입 (기본: info)
 * @param {number} duration - 표시 시간(ms, 기본: 3000)
 */
export function showToast(message, type = 'info', duration = 3000) {
  // 컨테이너가 없으면 생성
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    document.body.appendChild(container);
  }

  // 토스트 요소 생성 (FD-13 Zero-Emoji Chrome: 시맨틱 보더 + 텍스트)
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
  toast.textContent = String(message);

  container.appendChild(toast);

  // 애니메이션 후 제거
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(100%)';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}
