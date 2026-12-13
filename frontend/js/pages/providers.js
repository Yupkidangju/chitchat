// frontend/js/pages/providers.js
// 공급자(Provider) 관리 페이지 (PROV-H10, PROV-C02)
//
// Provider CRUD, 종류별 동적 입력 폼, 연결 테스트/모델 가져오기 로딩·0건 경고,
// 신규 생성 직후 원클릭 연결 테스트 및 모델 가져오기 동선을 제공한다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { setState } from '../store.js';

const OPENROUTER_BASE_URL = 'https://openrouter.ai/api/v1';

// 편집 모달에 기존 Provider 메타를 전달하기 위한 목록 캐시 및 중복 요청 가드
let providerById = new Map();
const inFlightActions = new Set();

function formatCacheTimestamp(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso);
  return date.toLocaleString('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * Provider 페이지를 렌더링한다.
 * @param {HTMLElement} container - #page-container
 */
export async function renderProviders(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">공급자 관리</h2>
        <button type="button" class="btn btn-primary" id="btn-add-provider">+ 새 공급자</button>
      </div>
      <div id="provider-list" class="provider-list">
        <p style="color: var(--text-secondary);">로딩 중...</p>
      </div>
    </div>
    <div id="provider-form-modal" class="modal" style="display: none;"></div>
  `;

  // 공급자 목록 로드
  await loadProviders(signal);
  if (signal?.aborted) return;

  // 새 공급자 추가 버튼
  document.getElementById('btn-add-provider').addEventListener('click', () => {
    showProviderForm();
  });

  // 이벤트 위임 — data-action 기반 단일 핸들러
  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'editProvider': {
        const provider = providerById.get(actionId);
        if (provider) showProviderForm(provider);
        break;
      }
      case 'testProvider': testProvider(actionId, el); break;
      case 'fetchModels': fetchModels(actionId, el); break;
      case 'deleteProvider': deleteProvider(actionId); break;
      case 'closeProviderForm': closeProviderForm(); break;
    }
  }, { signal });
}

/**
 * 공급자 목록을 API에서 가져와 렌더링한다.
 */
async function loadProviders(signal) {
  const listEl = document.getElementById('provider-list');
  if (!listEl) return;
  try {
    const providers = await apiGet('/providers', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    setState('hasProviders', providers.length > 0);
    providerById = new Map(providers.map(p => [p.id, p]));
    if (providers.length === 0) {
      listEl.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: var(--text-secondary);">
          <p style="font-size: 1.2rem;">공급자가 없습니다</p>
          <p>위의 '+ 새 공급자' 버튼으로 Gemini, OpenRouter 또는 LM Studio를 추가하세요.</p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = providers.map(p => {
      const cachedCount = Number(p.cached_model_count ?? 0);
      const cacheBadge = cachedCount > 0
        ? `<span class="badge">캐시 모델 ${cachedCount}개</span>`
        : '<span class="badge badge-warning">캐시 0개</span>';
      const fetchedLabel = p.cache_fetched_at
        ? `<span class="text-muted" style="font-size: 0.75rem;">갱신: ${escapeHtml(formatCacheTimestamp(p.cache_fetched_at))}</span>`
        : '';
      return `
      <div class="provider-card">
        <div class="provider-info">
          <span class="provider-kind-badge">${getKindLabel(p.provider_kind)}</span>
          <strong>${escapeHtml(p.name)}</strong>
          ${p.enabled !== false ? '<span class="provider-status active">활성</span>' : '<span class="badge badge-warning">비활성</span>'}
          ${p.has_api_key ? '<span class="badge">API Key 저장됨</span>' : ''}
          ${cacheBadge}
          ${fetchedLabel}
        </div>
        <div class="provider-actions">
          <button type="button" class="btn btn-sm" data-action="editProvider">편집</button>
          <button type="button" class="btn btn-sm" data-action="testProvider">테스트</button>
          <button type="button" class="btn btn-sm" data-action="fetchModels">모델 가져오기</button>
          <button type="button" class="btn btn-sm btn-danger" data-action="deleteProvider">삭제</button>
        </div>
      </div>
    `;
    }).join('');
    listEl.querySelectorAll('.provider-card').forEach((card, index) => {
      const provider = providers[index];
      card.dataset.id = provider.id;
      card.classList.toggle('disabled-provider', provider.enabled === false);
      card.querySelectorAll('[data-action]').forEach(action => { action.dataset.id = provider.id; });
      if (provider.enabled === false) {
        for (const selector of ['[data-action="testProvider"]', '[data-action="fetchModels"]']) {
          const btn = card.querySelector(selector);
          if (btn) {
            btn.disabled = true;
            btn.title = '비활성화된 공급자입니다. 편집에서 활성화한 뒤 사용하세요.';
          }
        }
      }
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

function getZeroModelsGuidance(kind) {
  switch (kind) {
    case 'lm_studio':
      return '가져온 모델이 0개입니다. LM Studio에서 채팅 모델을 로드(Loaded)하고 로컬 서버가 실행 중인지 확인하세요.';
    case 'gemini':
      return '가져온 채팅 가능 모델이 0개입니다. Gemini API Key 권한과 사용 가능한 모델 상태를 확인하세요.';
    case 'openrouter':
      return '가져온 텍스트 채팅 모델이 0개입니다. OpenRouter API Key와 계정 상태를 확인하세요.';
    default:
      return '가져온 모델이 0개입니다. 공급자 설정과 모델 로드 상태를 확인하세요.';
  }
}

/**
 * 공급자 종류(#pf-kind)에 맞춰 API Key 필수 여부·힌트 및 Base URL 입력 정책을 동적으로 갱신한다 (PROV-H10).
 */
function syncProviderFormByKind(kind, existing = null) {
  const apiKeyLabel = document.getElementById('pf-apikey-label');
  const apiKeyInput = document.getElementById('pf-apikey');
  const apiKeyHint = document.getElementById('pf-apikey-hint');
  const baseUrlGroup = document.getElementById('pf-baseurl-group');
  const baseUrlLabel = document.getElementById('pf-baseurl-label');
  const baseUrlInput = document.getElementById('pf-baseurl');
  const baseUrlHint = document.getElementById('pf-baseurl-hint');
  const geminiNotice = document.getElementById('pf-gemini-notice');

  const hasSavedKey = Boolean(existing?.has_api_key);

  if (kind === 'gemini') {
    if (baseUrlGroup) baseUrlGroup.style.display = 'none';
    if (baseUrlInput) {
      baseUrlInput.value = '';
      baseUrlInput.readOnly = true;
    }
    if (geminiNotice) geminiNotice.style.display = 'block';
    if (apiKeyLabel) apiKeyLabel.textContent = hasSavedKey ? 'API Key (변경 시에만 입력)' : 'API Key (필수)';
    if (apiKeyInput) {
      apiKeyInput.required = !hasSavedKey;
      apiKeyInput.placeholder = hasSavedKey ? '기존 키 유지 (변경 시에만 입력)' : 'AIza...';
    }
    if (apiKeyHint) {
      apiKeyHint.textContent = 'Google AI Studio에서 발급한 Gemini API Key(AIza...)를 입력하세요.';
    }
  } else if (kind === 'openrouter') {
    if (baseUrlGroup) baseUrlGroup.style.display = 'block';
    if (geminiNotice) geminiNotice.style.display = 'none';
    if (baseUrlLabel) baseUrlLabel.textContent = 'Base URL (공식 엔드포인트 고정)';
    if (baseUrlInput) {
      baseUrlInput.value = existing?.base_url || OPENROUTER_BASE_URL;
      baseUrlInput.readOnly = true;
      baseUrlInput.placeholder = OPENROUTER_BASE_URL;
    }
    if (baseUrlHint) {
      baseUrlHint.textContent = 'OpenRouter 공식 API 주소(https://openrouter.ai/api/v1)를 사용합니다.';
    }
    if (apiKeyLabel) apiKeyLabel.textContent = hasSavedKey ? 'API Key (변경 시에만 입력)' : 'API Key (필수)';
    if (apiKeyInput) {
      apiKeyInput.required = !hasSavedKey;
      apiKeyInput.placeholder = hasSavedKey ? '기존 키 유지 (변경 시에만 입력)' : 'sk-or-...';
    }
    if (apiKeyHint) {
      apiKeyHint.textContent = 'OpenRouter에서 발급한 API Key(sk-or-...)를 입력하세요.';
    }
  } else {
    if (baseUrlGroup) baseUrlGroup.style.display = 'block';
    if (geminiNotice) geminiNotice.style.display = 'none';
    if (baseUrlLabel) baseUrlLabel.textContent = 'Base URL (로컬 서버)';
    if (baseUrlInput) {
      baseUrlInput.readOnly = false;
      baseUrlInput.placeholder = 'http://localhost:1234/v1';
      if (!existing && baseUrlInput.value === OPENROUTER_BASE_URL) {
        baseUrlInput.value = '';
      }
    }
    if (baseUrlHint) {
      baseUrlHint.textContent = '비워두면 http://localhost:1234/v1 을 사용합니다 (/v1 생략 시 자동 보정).';
    }
    if (apiKeyLabel) apiKeyLabel.textContent = 'API Key (선택 · 로컬 토큰)';
    if (apiKeyInput) {
      apiKeyInput.required = false;
      apiKeyInput.placeholder = hasSavedKey ? '기존 로컬 토큰 유지 (변경 시에만 입력)' : '로컬 인증 미사용 시 비워두세요';
    }
    if (apiKeyHint) {
      apiKeyHint.textContent = 'LM Studio 로컬 서버에 인증 토큰을 설정한 경우에만 입력하세요.';
    }
  }
}

/**
 * 신규 공급자 저장 직후 원클릭 연결 테스트 및 모델 가져오기 단계를 표시한다 (PROV-H10).
 */
function showPostCreateQuickSetup(modal, created) {
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">공급자 등록 완료 — ${escapeHtml(created.name)}</h3>
      <p class="text-secondary" style="font-size: 0.9rem; margin-bottom: 1rem;">
        바로 연결 테스트와 모델 목록 가져오기를 실행해 모델 설정을 준비할 수 있습니다.
      </p>
      <div id="pf-quick-status" class="text-secondary" role="status" style="font-size: 0.85rem; margin-bottom: 1rem;"></div>
      <div class="form-actions">
        <button type="button" class="btn btn-primary" id="btn-quick-test-fetch">연결 테스트 및 모델 가져오기</button>
        <button type="button" class="btn" data-action="closeProviderForm">닫기</button>
      </div>
    </div>
  `;
  modal.ariaLabel = '공급자 연결 및 모델 가져오기';
  const quickBtn = document.getElementById('btn-quick-test-fetch');
  quickBtn?.focus();
  const statusEl = document.getElementById('pf-quick-status');
  let completed = false;

  quickBtn.addEventListener('click', async () => {
    if (completed) {
      closeProviderForm();
      return;
    }
    quickBtn.disabled = true;
    quickBtn.textContent = '연결 테스트 중...';
    statusEl.textContent = '공급자 연결을 확인하고 있습니다...';
    statusEl.style.color = 'var(--text-secondary)';
    try {
      const testRes = await apiPost(`/providers/${created.id}/test`, {});
      if (!testRes.ok) {
        statusEl.textContent = `연결 실패: ${testRes.message || '응답을 확인할 수 없습니다.'}`;
        statusEl.style.color = 'var(--danger)';
        showToast(`연결 실패: ${testRes.message || '오류'}`, 'error', 5000);
        quickBtn.disabled = false;
        quickBtn.textContent = '다시 시도';
        return;
      }

      quickBtn.textContent = '모델 가져오는 중...';
      statusEl.textContent = `연결 성공 (${testRes.message || 'OK'}). 모델 목록을 가져오는 중입니다...`;
      const models = await apiPost(`/providers/${created.id}/fetch-models`, {});
      const count = Array.isArray(models) ? models.length : 0;
      if (count === 0) {
        const guidance = getZeroModelsGuidance(created.provider_kind);
        statusEl.textContent = guidance;
        statusEl.style.color = 'var(--warning)';
        showToast(guidance, 'warning', 6000);
        quickBtn.disabled = false;
        quickBtn.textContent = '모델 다시 가져오기';
      } else {
        completed = true;
        statusEl.textContent = `${count}개 모델을 가져왔습니다. 이제 '모델 설정' 탭에서 모델 프로필을 추가할 수 있습니다.`;
        statusEl.style.color = 'var(--success)';
        showToast(`${count}개 모델을 가져왔습니다.`, 'success');
        quickBtn.disabled = false;
        quickBtn.textContent = '완료';
      }
      await loadProviders();
    } catch (err) {
      statusEl.textContent = `실패: ${err.message}`;
      statusEl.style.color = 'var(--danger)';
      showToast(`실패: ${err.message}`, 'error', 5000);
      quickBtn.disabled = false;
      quickBtn.textContent = '다시 시도';
    }
  });
}

/**
 * 공급자 생성/수정 폼을 표시한다.
 */
function showProviderForm(existing = null) {
  const modal = document.getElementById('provider-form-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">${existing ? '공급자 수정' : '새 공급자 추가'}</h3>
      <form id="provider-form">
        <div class="form-group">
          <label for="pf-name">이름</label>
          <input type="text" id="pf-name" class="input" required>
        </div>
        <div class="form-group">
          <label for="pf-kind">종류</label>
          <select id="pf-kind" class="input">
            <option value="gemini">Google Gemini</option>
            <option value="openrouter">OpenRouter</option>
            <option value="lm_studio">LM Studio</option>
          </select>
        </div>
        <div id="pf-gemini-notice" class="form-group" style="display: none; padding: 8px 10px; border: 1px solid var(--border); border-radius: var(--border-radius); background: var(--bg-secondary);">
          <small class="text-secondary" style="display: block;">
            Google Gemini는 공식 API 엔드포인트를 자동으로 사용하므로 Base URL을 입력할 필요가 없습니다.
          </small>
        </div>
        <div class="form-group">
          <label for="pf-apikey" id="pf-apikey-label">API Key</label>
          <input type="password" id="pf-apikey" class="input" autocomplete="off">
          <small id="pf-apikey-hint" class="text-muted" style="font-size: 0.75rem; display: block; margin-top: 4px;"></small>
        </div>
        <div class="form-group" id="pf-baseurl-group">
          <label for="pf-baseurl" id="pf-baseurl-label">Base URL</label>
          <input type="text" id="pf-baseurl" class="input">
          <small id="pf-baseurl-hint" class="text-muted" style="font-size: 0.75rem; display: block; margin-top: 4px;"></small>
        </div>
        <div class="form-group">
          <label for="pf-timeout">타임아웃 (초)</label>
          <input type="number" id="pf-timeout" class="input" min="5" max="300" step="1" required>
        </div>
        <div class="form-group">
          <label style="display: inline-flex; align-items: center; gap: 0.5rem; cursor: pointer;">
            <input type="checkbox" id="pf-enabled" checked>
            공급자 활성화 (비활성화 시 채팅·Vibe Fill·모델 조회에서 차단됩니다)
          </label>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-submit-provider">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeProviderForm">취소</button>
        </div>
      </form>
    </div>
  `;

  const kindSelect = document.getElementById('pf-kind');
  document.getElementById('pf-name').value = existing?.name || '';
  kindSelect.value = existing?.provider_kind || 'gemini';
  kindSelect.disabled = Boolean(existing);
  document.getElementById('pf-baseurl').value = existing?.base_url || '';
  document.getElementById('pf-timeout').value = String(existing?.timeout_seconds || 60);
  document.getElementById('pf-enabled').checked = existing ? existing.enabled !== false : true;

  syncProviderFormByKind(kindSelect.value, existing);
  kindSelect.addEventListener('change', () => {
    syncProviderFormByKind(kindSelect.value, existing);
  });

  activateDialog(modal, { initialFocus: '#pf-name', label: 'Provider 편집' });

  let submitting = false;
  document.getElementById('provider-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (submitting) return;

    const name = document.getElementById('pf-name').value.trim();
    if (!name) {
      showToast('공급자 이름을 입력하세요.', 'warning');
      document.getElementById('pf-name').focus();
      return;
    }

    const kind = existing ? existing.provider_kind : kindSelect.value;
    const rawApiKey = document.getElementById('pf-apikey').value.trim();
    if (!existing && (kind === 'gemini' || kind === 'openrouter') && !rawApiKey) {
      showToast('API Key를 입력하세요.', 'warning');
      document.getElementById('pf-apikey').focus();
      return;
    }

    const timeoutRaw = document.getElementById('pf-timeout').value.trim();
    const timeoutSeconds = Number.parseInt(timeoutRaw, 10);
    if (!Number.isInteger(timeoutSeconds) || String(timeoutSeconds) !== timeoutRaw || timeoutSeconds < 5 || timeoutSeconds > 300) {
      showToast('타임아웃은 5~300 사이의 정수(초)로 입력하세요.', 'warning');
      document.getElementById('pf-timeout').focus();
      return;
    }

    const baseUrlValue = kind === 'gemini'
      ? null
      : (document.getElementById('pf-baseurl').value.trim() || null);

    const enabled = Boolean(document.getElementById('pf-enabled')?.checked ?? true);

    const body = {
      name,
      provider_kind: kind,
      api_key: rawApiKey || null,
      base_url: baseUrlValue,
      timeout_seconds: timeoutSeconds,
      enabled,
    };

    const submitBtn = document.getElementById('btn-submit-provider');
    submitting = true;
    submitBtn.disabled = true;
    submitBtn.textContent = existing ? '수정 중...' : '생성 중...';

    try {
      if (existing) {
        await apiPut(`/providers/${existing.id}`, body);
        showToast('공급자가 수정되었습니다.', 'success');
        closeProviderForm();
        await loadProviders();
      } else {
        const created = await apiPost('/providers', body);
        showToast('공급자가 생성되었습니다.', 'success');
        await loadProviders();
        if (created.enabled === false) {
          closeProviderForm();
        } else {
          showPostCreateQuickSetup(modal, created);
        }
      }
    } catch (err) {
      submitting = false;
      if (submitBtn.isConnected) {
        submitBtn.disabled = false;
        submitBtn.textContent = existing ? '수정' : '생성';
      }
      showToast(`오류: ${err.message}`, 'error', 5000);
    }
  });
}

function closeProviderForm() {
  closeDialog(document.getElementById('provider-form-modal'));
}

async function testProvider(id, triggerBtn = null) {
  const key = `test:${id}`;
  if (inFlightActions.has(key)) return;
  inFlightActions.add(key);
  const originalText = triggerBtn?.textContent || '테스트';
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.textContent = '테스트 중...';
  }
  try {
    const result = await apiPost(`/providers/${id}/test`, {});
    showToast(result.ok ? `연결 성공: ${result.message || 'OK'}` : `연결 실패: ${result.message}`, result.ok ? 'success' : 'error', 4000);
  } catch (err) {
    showToast(`테스트 실패: ${err.message}`, 'error', 5000);
  } finally {
    inFlightActions.delete(key);
    if (triggerBtn?.isConnected) {
      triggerBtn.disabled = false;
      triggerBtn.textContent = originalText;
    }
  }
}

async function fetchModels(id, triggerBtn = null) {
  const key = `fetch:${id}`;
  if (inFlightActions.has(key)) return;
  inFlightActions.add(key);
  const originalText = triggerBtn?.textContent || '모델 가져오기';
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.textContent = '가져오는 중...';
  }
  try {
    const models = await apiPost(`/providers/${id}/fetch-models`, {});
    const count = Array.isArray(models) ? models.length : 0;
    if (count === 0) {
      const kind = providerById.get(id)?.provider_kind || '';
      showToast(getZeroModelsGuidance(kind), 'warning', 6000);
    } else {
      showToast(`${count}개 모델을 가져왔습니다.`, 'success');
    }
    await loadProviders();
  } catch (err) {
    showToast(`모델 가져오기 실패: ${err.message}`, 'error', 5000);
  } finally {
    inFlightActions.delete(key);
    if (triggerBtn?.isConnected) {
      triggerBtn.disabled = false;
      triggerBtn.textContent = originalText;
    }
  }
}

async function deleteProvider(id) {
  if (!confirm('이 공급자를 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/providers/${id}`);
    showToast('공급자가 삭제되었습니다.', 'success');
    await loadProviders();
  } catch (err) {
    showToast(`삭제 실패: ${err.message}`, 'error', 5000);
  }
}

function getKindLabel(kind) {
  return { gemini: 'Gemini', openrouter: 'OpenRouter', lm_studio: 'LM Studio' }[kind] || kind;
}

// [v1.0.0 삭제] escapeHtml() — api.js 전역 모듈로 이동 (교훈 12번, 의존성 명시화)
