// frontend/js/pages/models.js
// 모델 설정 페이지 (PROV-H04, PROV-H11, PROV-M06)
//
// Provider 선택 -> 인라인 새로고침 + 검색 필터 + Capability 배지 +
// 지원 파라미터 기반 구조화 입력 폼 ↔ 고급 JSON 양방향 토글 -> ModelProfile CRUD.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, populateModelSelect, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { getState } from '../store.js';

// 편집 모달에 기존 ModelProfile 데이터를 전달하기 위한 캐시
let modelProfileById = new Map();

const PARAM_SCHEMA = [
  { key: 'temperature', label: 'Temperature', type: 'float', min: '0', max: '2', step: '0.05', placeholder: '예: 0.7' },
  { key: 'top_p', label: 'Top P', type: 'float', min: '0', max: '1', step: '0.05', placeholder: '예: 0.95' },
  { key: 'top_k', label: 'Top K', type: 'int', min: '1', max: '100', step: '1', placeholder: '예: 40' },
  { key: 'max_output_tokens', label: '최대 출력 토큰', type: 'int', min: '1', max: '65536', step: '1', placeholder: '예: 2048' },
  { key: 'presence_penalty', label: 'Presence Penalty', type: 'float', min: '-2', max: '2', step: '0.1', placeholder: '예: 0.0' },
  { key: 'frequency_penalty', label: 'Frequency Penalty', type: 'float', min: '-2', max: '2', step: '0.1', placeholder: '예: 0.0' },
  { key: 'seed', label: 'Seed', type: 'int', min: '0', max: '2147483647', step: '1', placeholder: '정수 시드' },
  { key: 'stop', label: 'Stop 시퀀스 (쉼표 구분)', type: 'csv', placeholder: '예: ###, END' },
];

const FALLBACK_PARAM_KEYS = ['temperature', 'top_p', 'max_output_tokens'];

function navigateToSettingsTab(tab) {
  document.dispatchEvent(new CustomEvent('chitchat:navigate-settings', { detail: { tab } }));
}

function formatFetchedTime(iso) {
  if (!iso) return '';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return String(iso);
  return dt.toLocaleString('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function parseSettingsObject(rawText) {
  const trimmed = String(rawText || '').trim() || '{}';
  const parsed = JSON.parse(trimmed);
  if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('설정 JSON은 객체({}) 형식이어야 합니다.');
  }
  return parsed;
}

/**
 * 모델 설정 페이지를 렌더링한다.
 * @param {HTMLElement} container - #settings-panel-content
 */
export async function renderModels(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">모델 설정</h2>
        <button type="button" class="btn btn-primary" id="btn-add-model-profile">+ 새 모델 프로필</button>
      </div>
      <div id="model-profile-list">
        <p style="color: var(--text-secondary);">로딩 중...</p>
      </div>
    </div>
    <div id="model-form-modal" class="modal" style="display: none;"></div>
  `;

  await loadModelProfiles(signal);
  if (signal?.aborted) return;

  document.getElementById('btn-add-model-profile').addEventListener('click', () => {
    showModelProfileForm(null, signal);
  });

  // 이벤트 위임 — data-action 기반 단일 핸들러
  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'editModelProfile': {
        const profile = modelProfileById.get(actionId);
        if (profile) showModelProfileForm(profile, signal);
        break;
      }
      case 'deleteModelProfile': deleteModelProfile(actionId); break;
      case 'goToProviders': navigateToSettingsTab('providers'); break;
      case 'closeModal': {
        const mid = el.dataset.modalId;
        if (mid) { const modal = document.getElementById(mid); if (modal) closeDialog(modal); }
        break;
      }
    }
  }, { signal });
}

/**
 * ModelProfile 목록을 API에서 가져와 렌더링한다.
 */
async function loadModelProfiles(signal) {
  const listEl = document.getElementById('model-profile-list');
  if (!listEl) return;
  try {
    const profiles = await apiGet('/model-profiles', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    modelProfileById = new Map(profiles.map(p => [p.id, p]));
    if (profiles.length === 0) {
      listEl.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: var(--text-secondary);">
          <p style="font-size: 1.15rem; color: var(--text-primary); margin-bottom: 0.4rem;">모델 프로필이 없습니다</p>
          <p>먼저 공급자를 등록하고 모델을 가져온 후, 모델 프로필을 추가하세요.</p>
          <div class="empty-shortcuts">
            <button type="button" class="btn btn-sm" data-action="goToProviders">공급자 설정으로 이동</button>
          </div>
        </div>
      `;
      return;
    }

    listEl.innerHTML = profiles.map(p => `
      <div class="profile-card">
        <div class="profile-info">
          <strong>${escapeHtml(p.name)}</strong>
          <span class="text-secondary" style="font-size: 0.8rem;">모델: ${escapeHtml(p.model_id)}</span>
        </div>
        <div class="profile-actions">
          <button type="button" class="btn btn-sm" data-action="editModelProfile">편집</button>
          <button type="button" class="btn btn-sm btn-danger" data-action="deleteModelProfile">삭제</button>
        </div>
      </div>
    `).join('');
    listEl.querySelectorAll('.profile-card').forEach((card, index) => {
      const id = profiles[index].id;
      card.dataset.id = id;
      card.querySelectorAll('[data-action]').forEach(action => { action.dataset.id = id; });
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

/**
 * ModelProfile 생성/수정 폼을 표시한다.
 */
async function showModelProfileForm(existing = null, signal) {
  const modal = document.getElementById('model-form-modal');
  if (!modal) return;
  modal.style.display = 'flex';

  // 공급자 목록 로드
  let providers = [];
  try {
    providers = await apiGet('/providers', { signal });
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted) return;
  }
  if (signal?.aborted || !modal.isConnected) return;

  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 640px;">
      <h3 class="card-title">${existing ? '모델 프로필 수정' : '새 모델 프로필 추가'}</h3>
      <form id="model-profile-form">
        <div class="form-group">
          <label for="mp-name">이름</label>
          <input type="text" id="mp-name" class="input" placeholder="예: Gemini Flash 기본" required>
        </div>
        <div class="form-group">
          <div class="mp-model-toolbar">
            <label for="mp-provider" style="margin: 0;">공급자</label>
            <button type="button" class="btn btn-sm" id="btn-mp-refresh-models" disabled>모델 새로고침</button>
          </div>
          <select id="mp-provider" class="input">
            <option value="">선택하세요</option>
          </select>
          <div id="mp-no-provider-hint" style="display: none; margin-top: 6px;">
            <span class="text-secondary" style="font-size: 0.8rem;">등록된 공급자가 없습니다.</span>
            <button type="button" class="btn btn-sm" id="btn-mp-go-providers" style="margin-left: 6px;">공급자 등록하기</button>
          </div>
          <div id="mp-cache-status" class="text-muted" style="font-size: 0.75rem; margin-top: 4px;"></div>
        </div>
        <div class="form-group">
          <div class="mp-model-toolbar">
            <label for="mp-model" style="margin: 0;">모델</label>
            <span id="mp-model-count" class="text-muted" style="font-size: 0.75rem;"></span>
          </div>
          <input type="search" id="mp-model-search" class="input" placeholder="모델 이름 또는 ID 검색..." autocomplete="off" style="margin-bottom: 6px; display: none;">
          <select id="mp-model" class="input" disabled>
            <option value="">먼저 공급자를 선택하세요</option>
          </select>
          <div id="mp-capability-badges" class="capability-badges"></div>
        </div>
        <div class="form-group">
          <div class="mp-model-toolbar">
            <label style="margin: 0;">모델 파라미터</label>
            <label style="display: inline-flex; align-items: center; gap: 5px; font-weight: 500; cursor: pointer; margin: 0;">
              <input type="checkbox" id="mp-json-toggle">
              고급 JSON
            </label>
          </div>
          <div id="mp-structured-wrap">
            <div id="mp-structured-params" class="mp-param-grid"></div>
            <small id="mp-params-hint" class="text-muted" style="font-size: 0.75rem; display: block; margin-top: 4px;"></small>
          </div>
          <div id="mp-json-wrap" style="display: none;">
            <textarea id="mp-settings" class="input mono" rows="4" placeholder='{"temperature": 0.7}'></textarea>
          </div>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-submit-model-profile">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="model-form-modal">취소</button>
        </div>
      </form>
    </div>
  `;

  const providerSelect = document.getElementById('mp-provider');
  const modelSelect = document.getElementById('mp-model');
  const searchInput = document.getElementById('mp-model-search');
  const countEl = document.getElementById('mp-model-count');
  const cacheStatusEl = document.getElementById('mp-cache-status');
  const badgesEl = document.getElementById('mp-capability-badges');
  const refreshBtn = document.getElementById('btn-mp-refresh-models');
  const jsonToggle = document.getElementById('mp-json-toggle');
  const structuredWrap = document.getElementById('mp-structured-wrap');
  const structuredParamsEl = document.getElementById('mp-structured-params');
  const paramsHintEl = document.getElementById('mp-params-hint');
  const jsonWrap = document.getElementById('mp-json-wrap');
  const settingsTextarea = document.getElementById('mp-settings');

  for (const provider of providers) {
    const option = document.createElement('option');
    option.value = provider.id;
    const disabledSuffix = provider.enabled === false ? ' [비활성]' : '';
    option.textContent = `${provider.name} (${provider.provider_kind})${disabledSuffix}`;
    providerSelect.appendChild(option);
  }
  if (providers.length === 0) {
    document.getElementById('mp-no-provider-hint').style.display = 'block';
    document.getElementById('btn-mp-go-providers').addEventListener('click', () => {
      closeDialog(modal);
      navigateToSettingsTab('providers');
    });
  }

  let currentSettings = {};
  try {
    currentSettings = parseSettingsObject(existing?.settings_json || '{}');
  } catch {
    currentSettings = {};
  }
  settingsTextarea.value = JSON.stringify(currentSettings, null, 2);
  document.getElementById('mp-name').value = existing?.name || '';

  const defaultProviderId = !existing ? getState('defaultProviderId') : '';
  const initialProviderId = existing?.provider_profile_id
    || (defaultProviderId && providers.some(p => p.id === defaultProviderId) ? defaultProviderId : '');
  if (initialProviderId) {
    providerSelect.value = initialProviderId;
  }

  let cachedModels = [];
  let modelById = new Map();

  const getSelectedModelMeta = () => modelById.get(modelSelect.value) || null;

  const renderCapabilityBadges = (model) => {
    badgesEl.replaceChildren();
    if (!model) return;
    const items = [];
    if (model.context_window_tokens) {
      items.push({ text: `컨텍스트 ${Number(model.context_window_tokens).toLocaleString()}`, cls: 'badge' });
    }
    if (model.max_output_tokens) {
      items.push({ text: `최대 출력 ${Number(model.max_output_tokens).toLocaleString()}`, cls: 'badge' });
    }
    if (model.supports_json_mode) {
      items.push({ text: 'JSON 지원', cls: 'badge badge-success' });
    }
    if (model.is_thinking) {
      items.push({ text: 'Thinking', cls: 'badge' });
    }
    if (model.is_expired) {
      items.push({ text: '캐시 만료 (새로고침 권장)', cls: 'badge badge-warning' });
    }
    for (const item of items) {
      const span = document.createElement('span');
      span.className = item.cls;
      span.textContent = item.text;
      badgesEl.appendChild(span);
    }
  };

  const renderStructuredParams = (model) => {
    structuredParamsEl.replaceChildren();
    const supported = Array.isArray(model?.supported_parameters) && model.supported_parameters.length > 0
      ? model.supported_parameters
      : FALLBACK_PARAM_KEYS;
    const supportedSet = new Set(supported);
    const activeDefs = PARAM_SCHEMA.filter(def => supportedSet.has(def.key));
    const defsToRender = activeDefs.length > 0 ? activeDefs : PARAM_SCHEMA.filter(def => FALLBACK_PARAM_KEYS.includes(def.key));

    for (const def of defsToRender) {
      const field = document.createElement('div');
      field.className = 'mp-param-field';
      const label = document.createElement('label');
      label.textContent = def.label;
      const input = document.createElement('input');
      input.className = 'input mp-param-input';
      input.dataset.paramKey = def.key;
      input.dataset.paramType = def.type;
      input.placeholder = def.placeholder || '';
      if (def.type === 'csv') {
        input.type = 'text';
        const val = currentSettings[def.key];
        input.value = Array.isArray(val) ? val.join(', ') : (val ? String(val) : '');
      } else {
        input.type = 'number';
        if (def.min !== undefined) input.min = def.min;
        if (def.key === 'max_output_tokens' && model?.max_output_tokens) {
          input.max = String(model.max_output_tokens);
          input.placeholder = `최대 ${Number(model.max_output_tokens).toLocaleString()}`;
        } else if (def.max !== undefined) {
          input.max = def.max;
        }
        if (def.step !== undefined) input.step = def.step;
        const val = currentSettings[def.key];
        input.value = val !== undefined && val !== null ? String(val) : '';
      }
      field.append(label, input);
      structuredParamsEl.appendChild(field);
    }

    if (Array.isArray(model?.supported_parameters) && model.supported_parameters.length > 0) {
      paramsHintEl.textContent = `이 모델 지원 파라미터: ${model.supported_parameters.join(', ')}`;
    } else {
      paramsHintEl.textContent = '비워둔 항목은 모델 기본값을 사용합니다.';
    }
  };

  const collectStructuredParams = () => {
    const next = { ...currentSettings };
    const renderedKeys = new Set();
    for (const input of structuredParamsEl.querySelectorAll('.mp-param-input')) {
      const key = input.dataset.paramKey;
      const type = input.dataset.paramType;
      renderedKeys.add(key);
      const raw = input.value.trim();
      if (!raw) {
        delete next[key];
        continue;
      }
      if (type === 'csv') {
        const list = raw.split(',').map(item => item.trim()).filter(Boolean);
        if (list.length > 0) next[key] = list;
        else delete next[key];
      } else if (type === 'int') {
        const num = Number.parseInt(raw, 10);
        if (!Number.isFinite(num)) throw new Error(`${key}는 정수여야 합니다.`);
        next[key] = num;
      } else {
        const num = Number.parseFloat(raw);
        if (!Number.isFinite(num)) throw new Error(`${key}는 숫자여야 합니다.`);
        next[key] = num;
      }
    }
    // 모델이 지원 파라미터 목록을 명시한 경우 미지원 파라미터를 자동 정리
    const model = getSelectedModelMeta();
    if (Array.isArray(model?.supported_parameters) && model.supported_parameters.length > 0) {
      const supportedSet = new Set(model.supported_parameters);
      for (const key of Object.keys(next)) {
        if (!supportedSet.has(key) && !renderedKeys.has(key)) {
          delete next[key];
        }
      }
    }
    return next;
  };

  structuredParamsEl.addEventListener('input', () => {
    try {
      currentSettings = collectStructuredParams();
      settingsTextarea.value = JSON.stringify(currentSettings, null, 2);
    } catch { /* 입력 중간 상태 무시 */ }
  });

  jsonToggle.addEventListener('change', () => {
    if (jsonToggle.checked) {
      try {
        currentSettings = collectStructuredParams();
      } catch (err) {
        showToast(`파라미터 입력 오류: ${err.message}`, 'error', 4000);
        jsonToggle.checked = false;
        return;
      }
      settingsTextarea.value = JSON.stringify(currentSettings, null, 2);
      structuredWrap.style.display = 'none';
      jsonWrap.style.display = 'block';
    } else {
      try {
        currentSettings = parseSettingsObject(settingsTextarea.value);
        renderStructuredParams(getSelectedModelMeta());
        jsonWrap.style.display = 'none';
        structuredWrap.style.display = 'block';
      } catch (err) {
        showToast(`JSON 구문 오류로 폼 모드로 전환할 수 없습니다: ${err.message}`, 'error', 5000);
        jsonToggle.checked = true;
      }
    }
  });

  const applyModelFilter = (preferredModelId = '') => {
    const query = searchInput.value.trim().toLowerCase();
    const currentSelected = preferredModelId || modelSelect.value;
    const filtered = query
      ? cachedModels.filter(m =>
        String(m.model_id || '').toLowerCase().includes(query)
        || String(m.display_name || '').toLowerCase().includes(query))
      : cachedModels;

    if (cachedModels.length === 0 && !currentSelected) {
      populateModelSelect(modelSelect, [], '캐시된 모델이 없습니다 — 우측 [모델 새로고침]을 누르세요');
      modelSelect.disabled = true;
      countEl.textContent = '0개';
      renderCapabilityBadges(null);
      renderStructuredParams(null);
      return;
    }

    if (filtered.length === 0 && !currentSelected) {
      populateModelSelect(modelSelect, [], '검색 결과와 일치하는 모델이 없습니다');
      modelSelect.disabled = true;
      countEl.textContent = `0 / ${cachedModels.length}개`;
      renderCapabilityBadges(null);
      return;
    }

    populateModelSelect(modelSelect, filtered);
    if (currentSelected) {
      const hasOption = [...modelSelect.options].some(opt => opt.value === currentSelected);
      if (!hasOption) {
        const fallback = document.createElement('option');
        fallback.value = currentSelected;
        const meta = modelById.get(currentSelected);
        fallback.textContent = meta
          ? `${meta.display_name || meta.model_id} (선택 유지)`
          : `${currentSelected} (현재 저장값)`;
        modelSelect.prepend(fallback);
      }
      modelSelect.value = currentSelected;
    }
    modelSelect.disabled = false;
    countEl.textContent = query
      ? `표시 ${filtered.length} / 전체 ${cachedModels.length}개`
      : `총 ${cachedModels.length}개`;
    const activeMeta = getSelectedModelMeta();
    renderCapabilityBadges(activeMeta);
    if (!jsonToggle.checked) renderStructuredParams(activeMeta);
  };

  const updateCacheStatus = (models) => {
    if (!providerSelect.value) {
      cacheStatusEl.textContent = '';
      return;
    }
    if (!models.length) {
      cacheStatusEl.textContent = '캐시된 모델이 없습니다. [모델 새로고침] 버튼으로 목록을 가져오세요.';
      cacheStatusEl.style.color = 'var(--warning)';
      return;
    }
    const expired = models.some(m => m.is_expired);
    const fetchedAt = models.find(m => m.fetched_at)?.fetched_at;
    const timeLabel = fetchedAt ? formatFetchedTime(fetchedAt) : '';
    if (expired) {
      cacheStatusEl.textContent = `캐시 만료 (24시간 초과${timeLabel ? ` · ${timeLabel}` : ''}) — 새 모델 생성 전 [모델 새로고침]이 필요합니다.`;
      cacheStatusEl.style.color = 'var(--warning)';
    } else {
      cacheStatusEl.textContent = `캐시 ${models.length}개${timeLabel ? ` · 마지막 갱신 ${timeLabel}` : ''}`;
      cacheStatusEl.style.color = 'var(--text-muted)';
    }
  };

  const loadModelsForProvider = async (providerId, selectedModelId = '', prefetchedModels = null) => {
    refreshBtn.disabled = !providerId;
    if (!providerId) {
      cachedModels = [];
      modelById = new Map();
      searchInput.style.display = 'none';
      searchInput.value = '';
      countEl.textContent = '';
      cacheStatusEl.textContent = '';
      modelSelect.disabled = true;
      modelSelect.innerHTML = '<option value="">먼저 공급자를 선택하세요</option>';
      renderCapabilityBadges(null);
      renderStructuredParams(null);
      return;
    }

    try {
      const models = prefetchedModels ?? await apiGet(`/providers/${providerId}/models`, { signal });
      if (signal?.aborted || !modelSelect.isConnected) return;
      cachedModels = Array.isArray(models) ? models : [];
      modelById = new Map(cachedModels.map(m => [m.model_id, m]));
      searchInput.style.display = cachedModels.length > 0 ? 'block' : 'none';
      updateCacheStatus(cachedModels);
      applyModelFilter(selectedModelId);
    } catch (err) {
      if (err.name === 'AbortError' || signal?.aborted || !modelSelect.isConnected) return;
      cachedModels = [];
      modelById = new Map();
      searchInput.style.display = 'none';
      if (selectedModelId) {
        const fallback = document.createElement('option');
        fallback.value = selectedModelId;
        fallback.textContent = `${selectedModelId} (현재 저장값)`;
        modelSelect.replaceChildren(fallback);
        modelSelect.value = selectedModelId;
        modelSelect.disabled = false;
      } else {
        modelSelect.innerHTML = '<option value="">모델 로드 실패</option>';
        modelSelect.disabled = true;
      }
      renderCapabilityBadges(null);
      renderStructuredParams(null);
    }
  };

  refreshBtn.addEventListener('click', async () => {
    const providerId = providerSelect.value;
    if (!providerId) return;
    refreshBtn.disabled = true;
    refreshBtn.textContent = '새로고침 중...';
    const prevSelected = modelSelect.value;
    try {
      const models = await apiPost(`/providers/${providerId}/fetch-models`, {});
      if (!modal.isConnected) return;
      const count = Array.isArray(models) ? models.length : 0;
      if (count === 0) {
        showToast('가져온 모델이 0개입니다. 공급자 API Key 또는 로드된 모델을 확인하세요.', 'warning', 6000);
      } else {
        showToast(`${count}개 모델을 새로고침했습니다.`, 'success');
      }
      await loadModelsForProvider(providerId, prevSelected, models);
    } catch (err) {
      showToast(`모델 새로고침 실패: ${err.message}`, 'error', 5000);
    } finally {
      if (refreshBtn.isConnected) {
        refreshBtn.disabled = !providerSelect.value;
        refreshBtn.textContent = '모델 새로고침';
      }
    }
  });

  searchInput.addEventListener('input', () => {
    applyModelFilter();
  });

  modelSelect.addEventListener('change', () => {
    const meta = getSelectedModelMeta();
    renderCapabilityBadges(meta);
    if (!jsonToggle.checked) renderStructuredParams(meta);
  });

  renderStructuredParams(null);
  activateDialog(modal, { initialFocus: '#mp-name', label: existing ? 'Model profile 편집' : 'Model profile 생성' });

  if (initialProviderId) {
    await loadModelsForProvider(initialProviderId, existing?.model_id || '');
  }

  // 공급자 선택 시 모델 목록 로드
  providerSelect.addEventListener('change', async (e) => {
    searchInput.value = '';
    await loadModelsForProvider(e.target.value);
  });

  // 폼 제출
  let submitting = false;
  document.getElementById('model-profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (submitting) return;
    let settingsObj;
    try {
      settingsObj = jsonToggle.checked
        ? parseSettingsObject(settingsTextarea.value)
        : collectStructuredParams();
    } catch (err) {
      showToast(`설정 오류: ${err.message}`, 'error', 5000);
      return;
    }

    const body = {
      name: document.getElementById('mp-name').value.trim(),
      provider_profile_id: providerSelect.value,
      model_id: modelSelect.value,
      settings_json: JSON.stringify(settingsObj),
    };
    if (!body.name) {
      showToast('모델 프로필 이름을 입력하세요.', 'warning');
      return;
    }
    if (!body.provider_profile_id || !body.model_id) {
      showToast('공급자와 모델을 선택해주세요.', 'warning');
      return;
    }
    const submitBtn = document.getElementById('btn-submit-model-profile');
    submitting = true;
    submitBtn.disabled = true;
    submitBtn.textContent = existing ? '수정 중...' : '생성 중...';
    try {
      if (existing) {
        await apiPut(`/model-profiles/${existing.id}`, body);
        showToast('모델 프로필이 수정되었습니다.', 'success');
      } else {
        await apiPost('/model-profiles', body);
        showToast('모델 프로필이 생성되었습니다.', 'success');
      }
      closeDialog(modal);
      await loadModelProfiles();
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

async function deleteModelProfile(id) {
  if (!confirm('이 모델 프로필을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/model-profiles/${id}`);
    showToast('모델 프로필이 삭제되었습니다.', 'success');
    await loadModelProfiles();
  } catch (err) {
    showToast(`삭제 실패: ${err.message}`, 'error', 5000);
  }
}
