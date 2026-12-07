// frontend/js/pages/models.js
// [v1.0.0] 모델 설정 페이지
//
// Provider 선택 → 캐시된 모델 목록 → ModelProfile CRUD를 처리한다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, populateModelSelect, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { getState } from '../store.js';

// 편집 모달에 기존 ModelProfile 데이터를 전달하기 위한 캐시
let modelProfileById = new Map();

/**
 * 모델 설정 페이지를 렌더링한다.
 * @param {HTMLElement} container - #page-container
 */
export async function renderModels(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">모델 설정</h2>
        <button class="btn btn-primary" id="btn-add-model-profile">+ 새 모델 프로필</button>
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

  // [v1.1.1] 이벤트 위임 — data-action 기반 핸들러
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
          <p style="font-size: 1.2rem;">모델 프로필이 없습니다</p>
          <p>먼저 공급자를 등록하고 모델을 가져온 후, 모델 프로필을 추가하세요.</p>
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
          <button class="btn btn-sm" data-action="editModelProfile">편집</button>
          <button class="btn btn-sm btn-danger" data-action="deleteModelProfile">삭제</button>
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
    <div class="modal-content card">
      <h3 class="card-title">${existing ? '모델 프로필 수정' : '새 모델 프로필 추가'}</h3>
      <form id="model-profile-form">
        <div class="form-group">
          <label>이름</label>
          <input type="text" id="mp-name" class="input" placeholder="예: Gemini Flash 기본" required>
        </div>
        <div class="form-group">
          <label>공급자</label>
          <select id="mp-provider" class="input">
            <option value="">선택하세요</option>
          </select>
        </div>
        <div class="form-group">
          <label>모델</label>
          <select id="mp-model" class="input" disabled>
            <option value="">먼저 공급자를 선택하세요</option>
          </select>
        </div>
        <div class="form-group">
          <label>설정 (JSON)</label>
          <textarea id="mp-settings" class="input" rows="3" placeholder='{"temperature": 0.7}'></textarea>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="model-form-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  const providerSelect = document.getElementById('mp-provider');
  const modelSelect = document.getElementById('mp-model');
  for (const provider of providers) {
    const option = document.createElement('option');
    option.value = provider.id;
    option.textContent = `${provider.name} (${provider.provider_kind})`;
    providerSelect.appendChild(option);
  }
  document.getElementById('mp-name').value = existing?.name || '';
  document.getElementById('mp-settings').value = existing?.settings_json || '{}';
  const defaultProviderId = !existing ? getState('defaultProviderId') : '';
  const initialProviderId = existing?.provider_profile_id
    || (defaultProviderId && providers.some(p => p.id === defaultProviderId) ? defaultProviderId : '');
  if (initialProviderId) {
    providerSelect.value = initialProviderId;
  }

  const loadModelsForProvider = async (providerId, selectedModelId = '') => {
    if (!providerId) {
      modelSelect.disabled = true;
      modelSelect.innerHTML = '<option value="">먼저 공급자를 선택하세요</option>';
      return;
    }

    try {
      const models = await apiGet(`/providers/${providerId}/models`, { signal });
      if (signal?.aborted || !modelSelect.isConnected) return;
      if (models.length === 0 && !selectedModelId) {
        populateModelSelect(modelSelect, [], '캐시된 모델이 없습니다 — 먼저 모델을 가져오세요');
        modelSelect.disabled = true;
        return;
      }
      populateModelSelect(modelSelect, models);
      if (selectedModelId) {
        const hasOption = [...modelSelect.options].some(opt => opt.value === selectedModelId);
        if (!hasOption) {
          const fallback = document.createElement('option');
          fallback.value = selectedModelId;
          fallback.textContent = `${selectedModelId} (현재 저장값)`;
          modelSelect.prepend(fallback);
        }
        modelSelect.value = selectedModelId;
      }
      modelSelect.disabled = false;
    } catch {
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
    }
  };

  activateDialog(modal, { initialFocus: '#mp-name', label: existing ? 'Model profile 편집' : 'Model profile 생성' });

  if (initialProviderId) {
    await loadModelsForProvider(initialProviderId, existing?.model_id || '');
  }

  // 공급자 선택 시 모델 목록 로드
  providerSelect.addEventListener('change', async (e) => {
    await loadModelsForProvider(e.target.value);
  });

  // 폼 제출
  document.getElementById('model-profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {
      name: document.getElementById('mp-name').value,
      provider_profile_id: providerSelect.value,
      model_id: modelSelect.value,
      settings_json: document.getElementById('mp-settings').value || '{}',
    };
    if (!body.provider_profile_id || !body.model_id) {
      showToast('공급자와 모델을 선택해주세요.', 'warning');
      return;
    }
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
