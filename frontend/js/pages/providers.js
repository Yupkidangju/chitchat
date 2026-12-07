// frontend/js/pages/providers.js
// [v1.0.0] 공급자(Provider) 관리 페이지
//
// Provider CRUD, 연결 테스트, 모델 목록 가져오기를 UI에서 처리한다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';

// 편집 모달에 기존 Provider 메타를 전달하기 위한 목록 캐시
let providerById = new Map();

/**
 * Provider 페이지를 렌더링한다.
 * @param {HTMLElement} container - #page-container
 */
export async function renderProviders(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">공급자 관리</h2>
        <button class="btn btn-primary" id="btn-add-provider">+ 새 공급자</button>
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

  // [v1.1.1] 이벤트 위임 — data-action 기반 핸들러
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
      case 'testProvider': testProvider(actionId); break;
      case 'fetchModels': fetchModels(actionId); break;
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
    providerById = new Map(providers.map(p => [p.id, p]));
    if (providers.length === 0) {
      listEl.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: var(--text-secondary);">
          <p style="font-size: 1.2rem;">공급자가 없습니다</p>
          <p>위의 '+ 새 공급자' 버튼으로 추가하세요.</p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = providers.map(p => `
      <div class="provider-card">
        <div class="provider-info">
          <span class="provider-kind-badge">${getKindLabel(p.provider_kind)}</span>
          <strong>${escapeHtml(p.name)}</strong>
          <span class="provider-status">
            ${p.enabled ? '활성' : '비활성'}
          </span>
          ${p.has_api_key ? '<span class="badge">API Key 저장됨</span>' : ''}
        </div>
        <div class="provider-actions">
          <button class="btn btn-sm" data-action="editProvider">편집</button>
          <button class="btn btn-sm" data-action="testProvider">테스트</button>
          <button class="btn btn-sm" data-action="fetchModels">모델 가져오기</button>
          <button class="btn btn-sm btn-danger" data-action="deleteProvider">삭제</button>
        </div>
      </div>
    `).join('');
    listEl.querySelectorAll('.provider-card').forEach((card, index) => {
      const provider = providers[index];
      card.dataset.id = provider.id;
      card.querySelectorAll('[data-action]').forEach(action => { action.dataset.id = provider.id; });
      const status = card.querySelector('.provider-status');
      status?.classList.add(provider.enabled ? 'active' : 'inactive');
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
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
          <label>이름</label>
          <input type="text" id="pf-name" class="input" required>
        </div>
        <div class="form-group">
          <label>종류</label>
          <select id="pf-kind" class="input" ${existing ? 'disabled' : ''}>
            <option value="gemini" ${existing?.provider_kind === 'gemini' ? 'selected' : ''}>Google Gemini</option>
            <option value="openrouter" ${existing?.provider_kind === 'openrouter' ? 'selected' : ''}>OpenRouter</option>
            <option value="lm_studio" ${existing?.provider_kind === 'lm_studio' ? 'selected' : ''}>LM Studio</option>
          </select>
        </div>
        <div class="form-group">
          <label>API Key (선택)</label>
          <input type="password" id="pf-apikey" class="input" placeholder="sk-...">
        </div>
        <div class="form-group">
          <label>Base URL (선택)</label>
          <input type="text" id="pf-baseurl" class="input" placeholder="http://localhost:1234/v1">
        </div>
        <div class="form-group">
          <label>타임아웃 (초)</label>
          <input type="number" id="pf-timeout" class="input" min="5" max="300">
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeProviderForm">취소</button>
        </div>
      </form>
    </div>
  `;
  document.getElementById('pf-name').value = existing?.name || '';
  document.getElementById('pf-kind').value = existing?.provider_kind || 'gemini';
  const apiKeyInput = document.getElementById('pf-apikey');
  apiKeyInput.placeholder = existing?.has_api_key ? '기존 키 유지 (변경 시에만 입력)' : 'sk-...';
  document.getElementById('pf-baseurl').value = existing?.base_url || '';
  document.getElementById('pf-timeout').value = String(existing?.timeout_seconds || 60);
  activateDialog(modal, { initialFocus: '#pf-name', label: 'Provider 편집' });

  document.getElementById('provider-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {
      name: document.getElementById('pf-name').value,
      provider_kind: existing ? existing.provider_kind : document.getElementById('pf-kind').value,
      api_key: document.getElementById('pf-apikey').value || null,
      base_url: document.getElementById('pf-baseurl').value || null,
      timeout_seconds: parseInt(document.getElementById('pf-timeout').value, 10),
    };
    try {
      if (existing) {
        await apiPut(`/providers/${existing.id}`, body);
        showToast('공급자가 수정되었습니다.', 'success');
      } else {
        await apiPost('/providers', body);
        showToast('공급자가 생성되었습니다.', 'success');
      }
      closeProviderForm();
      await loadProviders();
    } catch (err) {
      showToast(`오류: ${err.message}`, 'error', 5000);
    }
  });
}

function closeProviderForm() {
  closeDialog(document.getElementById('provider-form-modal'));
}

async function testProvider(id) {
  try {
    const result = await apiPost(`/providers/${id}/test`, {});
    showToast(result.ok ? `연결 성공: ${result.message || 'OK'}` : `연결 실패: ${result.message}`, result.ok ? 'success' : 'error', 4000);
  } catch (err) {
    showToast(`테스트 실패: ${err.message}`, 'error', 5000);
  }
}

async function fetchModels(id) {
  try {
    const models = await apiPost(`/providers/${id}/fetch-models`, {});
    showToast(`${models.length}개 모델을 가져왔습니다.`, 'success');
  } catch (err) {
    showToast(`모델 가져오기 실패: ${err.message}`, 'error', 5000);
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
