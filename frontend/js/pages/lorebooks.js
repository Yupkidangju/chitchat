// frontend/js/pages/lorebooks.js
// [v1.1.0] 로어북 관리 페이지
//
// Lorebook CRUD + LoreEntry 관리 + AI Vibe Fill 생성 + 수동 편집 UI.
// [v1.1.0 변경사항]
// - AI 생성 모달: 캐릭터 복수 선택 + 바이브 입력 + Provider/Model 선택 → 엔트리 자동 생성
// - 엔트리 편집 모달: 제목, 키워드, 내용, 우선순위 필드 수정

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, populateModelSelect, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { getState } from '../store.js';

let lorebookById = new Map();
let activeLorebookName = '';

function resolveLorebookName(lorebookId, fallbackName = '') {
  return fallbackName || lorebookById.get(lorebookId)?.name || activeLorebookName || '로어북';
}

/**
 * 로어북 페이지를 렌더링한다.
 */
export async function renderLorebooks(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">로어북</h2>
        <button class="btn btn-primary" id="btn-add-lorebook">+ 새 로어북</button>
      </div>
      <div id="lorebook-list">
        <p style="color: var(--text-secondary);">로딩 중...</p>
      </div>
    </div>
    <div id="lb-detail" class="card" style="display: none; margin-top: 1rem;"></div>
    <div id="lb-modal" class="modal" style="display: none;"></div>
  `;

  await loadLorebooks(signal);
  if (signal?.aborted) return;

  document.getElementById('btn-add-lorebook').addEventListener('click', () => {
    showLorebookCreateModal();
  });

  // [v1.1.1] 이벤트 위임 — data-action 기반 핸들러
  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'showLoreEntries': showLoreEntries(actionId, el.dataset.extra1, signal); break;
      case 'editLorebook': {
        const book = lorebookById.get(actionId);
        if (book) showLorebookCreateModal(book);
        break;
      }
      case 'deleteLorebook': deleteLorebook(actionId); break;
      case 'showLoreVibeFillModal': showLoreVibeFillModal(actionId, el.dataset.extra1, signal); break;
      case 'showLoreEntryForm': showLoreEntryForm(actionId, el.dataset.extra1); break;
      case 'deleteLoreEntry': deleteLoreEntry(actionId, el.dataset.extra1, el.dataset.extra2); break;
      case 'showLoreEntryEditModal': {
        apiGet(`/lorebooks/entries/${actionId}`, { signal })
          .then(entry => {
            if (!signal?.aborted) showLoreEntryEditModal(entry);
          })
          .catch(() => {});
        break;
      }
      case 'closeModal': {
        const mid = el.dataset.modalId;
        if (mid) { const modal = document.getElementById(mid); if (modal) closeDialog(modal); }
        break;
      }
    }
  }, { signal });
}

async function loadLorebooks(signal) {
  const listEl = document.getElementById('lorebook-list');
  if (!listEl) return;
  try {
    const books = await apiGet('/lorebooks', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    lorebookById = new Map(books.map(b => [b.id, b]));
    if (books.length === 0) {
      listEl.innerHTML = '<div style="text-align: center; padding: 2rem; color: var(--text-secondary);"><p>로어북이 없습니다</p></div>';
      return;
    }
    listEl.innerHTML = books.map(b => `
      <div class="profile-card">
        <div class="profile-info" style="cursor: pointer;" data-action="showLoreEntries">
          <strong>${escapeHtml(b.name)}</strong>
          <span class="text-secondary" style="font-size: 0.8rem;">${escapeHtml(b.description || '설명 없음')}</span>
        </div>
        <div class="profile-actions">
          <button class="btn btn-sm" data-action="editLorebook">편집</button>
          <button class="btn btn-sm btn-danger" data-action="deleteLorebook">삭제</button>
        </div>
      </div>
    `).join('');
    listEl.querySelectorAll('.profile-card').forEach((card, index) => {
      const book = books[index];
      card.dataset.id = book.id;
      const info = card.querySelector('[data-action="showLoreEntries"]');
      info.dataset.id = book.id;
      info.dataset.extra1 = book.name;
      card.querySelector('[data-action="editLorebook"]').dataset.id = book.id;
      card.querySelector('[data-action="deleteLorebook"]').dataset.id = book.id;
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

function showLorebookCreateModal(existing = null) {
  const modal = document.getElementById('lb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">${existing ? '로어북 편집' : '새 로어북'}</h3>
      <form id="lb-create-form">
        <div class="form-group">
          <label for="lb-name">이름</label>
          <input type="text" id="lb-name" class="input" required>
        </div>
        <div class="form-group">
          <label for="lb-desc">설명</label>
          <textarea id="lb-desc" class="input" rows="2"></textarea>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="lb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  document.getElementById('lb-name').value = existing?.name || '';
  document.getElementById('lb-desc').value = existing?.description || '';
  activateDialog(modal, { initialFocus: '#lb-name', label: existing ? 'Lorebook 편집' : 'Lorebook 생성' });
  document.getElementById('lb-create-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {
      name: document.getElementById('lb-name').value,
      description: document.getElementById('lb-desc').value,
    };
    try {
      if (existing) {
        await apiPut(`/lorebooks/${existing.id}`, body);
        showToast('로어북이 수정되었습니다.', 'success');
      } else {
        await apiPost('/lorebooks', body);
        showToast('로어북이 생성되었습니다.', 'success');
      }
      closeDialog(modal);
      await loadLorebooks();
    } catch (err) { showToast(`오류: ${err.message}`, 'error', 5000); }
  });
}

async function deleteLorebook(id) {
  if (!confirm('이 로어북을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/lorebooks/${id}`);
    showToast('로어북이 삭제되었습니다.', 'success');
    await loadLorebooks();
    document.getElementById('lb-detail').style.display = 'none';
  } catch (err) { showToast(`삭제 실패: ${err.message}`, 'error', 5000); }
}

/**
 * [v1.1.0] 로어북의 LoreEntry 목록을 표시한다.
 * AI 생성 버튼과 엔트리별 편집/삭제 버튼을 포함한다.
 */
async function showLoreEntries(lorebookId, bookName, signal) {
  const resolvedName = resolveLorebookName(lorebookId, bookName);
  activeLorebookName = resolvedName;
  const detail = document.getElementById('lb-detail');
  if (!detail) return;
  detail.style.display = 'block';
  detail.innerHTML = '<p style="color: var(--text-secondary);">로딩 중...</p>';

  try {
    const entries = await apiGet(`/lorebooks/${lorebookId}/entries`, { signal });
    if (signal?.aborted || !detail.isConnected) return;
    let html = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
        <h3 class="card-title" style="margin: 0;">${escapeHtml(resolvedName)} 항목</h3>
        <div style="display: flex; gap: 0.5rem;">
          <button class="btn btn-primary btn-sm" data-action="showLoreVibeFillModal">AI 생성</button>
          <button class="btn btn-sm" data-action="showLoreEntryForm">+ 수동 추가</button>
        </div>
      </div>
    `;

    if (entries.length === 0) {
      html += '<p class="text-secondary">항목이 없습니다. "AI 생성"으로 캐릭터 기반 엔트리를 자동 생성하세요.</p>';
    } else {
      html += entries.map(e => `
        <div class="entry-item">
          <div><strong>${escapeHtml(e.title)}</strong> <span class="text-secondary">[${escapeHtml(e.activation_keys.join(', '))}]</span></div>
          <div class="text-secondary" style="font-size: 0.8rem; margin: 0.25rem 0;">${escapeHtml(e.content.substring(0, 120))}${e.content.length > 120 ? '...' : ''}</div>
          <div style="display: flex; gap: 0.5rem; margin-top: 0.25rem;">
            <button class="btn btn-sm" data-action="showLoreEntryEditModal">편집</button>
            <button class="btn btn-sm btn-danger" data-action="deleteLoreEntry">삭제</button>
          </div>
        </div>
      `).join('');
    }
    detail.innerHTML = html;
    const vibeButton = detail.querySelector('[data-action="showLoreVibeFillModal"]');
    vibeButton.dataset.id = lorebookId;
    vibeButton.dataset.extra1 = resolvedName;
    const addEntryButton = detail.querySelector('[data-action="showLoreEntryForm"]');
    addEntryButton.dataset.id = lorebookId;
    addEntryButton.dataset.extra1 = resolvedName;
    detail.querySelectorAll('.entry-item').forEach((item, index) => {
      const entry = entries[index];
      item.querySelector('[data-action="showLoreEntryEditModal"]').dataset.id = entry.id;
      const remove = item.querySelector('[data-action="deleteLoreEntry"]');
      remove.dataset.id = entry.id;
      remove.dataset.extra1 = lorebookId;
      remove.dataset.extra2 = resolvedName;
    });
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !detail.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    detail.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

// ━━━ 수동 엔트리 추가 모달 ━━━

function showLoreEntryForm(lorebookId, bookName = '') {
  const modal = document.getElementById('lb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">새 로어 항목</h3>
      <form id="le-form">
        <div class="form-group"><label>제목</label><input type="text" id="le-title" class="input" required></div>
        <div class="form-group"><label>활성화 키워드 (쉼표 구분)</label><input type="text" id="le-keys" class="input" placeholder="검, 마법, 성문"></div>
        <div class="form-group"><label>내용</label><textarea id="le-content" class="input" rows="4"></textarea></div>
        <div class="form-group"><label>우선순위</label><input type="number" id="le-priority" class="input" value="100" min="0" max="1000"></div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">추가</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="lb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  activateDialog(modal, { initialFocus: '#le-title', label: 'Lore entry 생성' });
  document.getElementById('le-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const keys = document.getElementById('le-keys').value.split(',').map(k => k.trim()).filter(Boolean);
    try {
      await apiPost(`/lorebooks/${lorebookId}/entries`, {
        title: document.getElementById('le-title').value,
        activation_keys: keys,
        content: document.getElementById('le-content').value,
        priority: parseInt(document.getElementById('le-priority').value),
        enabled: true,
      });
      closeDialog(modal);
      await showLoreEntries(lorebookId, resolveLorebookName(lorebookId, bookName));
    } catch (err) { showToast(`오류: ${err.message}`, 'error', 5000); }
  });
}

// ━━━ [v1.1.0] 엔트리 편집 모달 ━━━

/**
 * LoreEntry 편집 모달을 표시한다.
 * @param {object} entry - LoreEntryResponse 객체
 */
function showLoreEntryEditModal(entry) {
  const modal = document.getElementById('lb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">로어 항목 편집</h3>
      <form id="le-edit-form">
        <div class="form-group">
          <label>제목</label>
          <input type="text" id="le-edit-title" class="input" required>
        </div>
        <div class="form-group">
          <label>활성화 키워드 (쉼표 구분)</label>
          <input type="text" id="le-edit-keys" class="input">
        </div>
        <div class="form-group">
          <label>내용</label>
          <textarea id="le-edit-content" class="input" rows="6"></textarea>
        </div>
        <div class="form-group">
          <label>우선순위</label>
          <input type="number" id="le-edit-priority" class="input" min="0" max="1000">
        </div>
        <div class="form-group">
          <label style="display: flex; align-items: center; gap: 0.5rem;">
            <input type="checkbox" id="le-edit-enabled">
            활성화
          </label>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">저장</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="lb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  document.getElementById('le-edit-title').value = entry.title;
  document.getElementById('le-edit-keys').value = entry.activation_keys.join(', ');
  document.getElementById('le-edit-content').value = entry.content;
  document.getElementById('le-edit-priority').value = String(entry.priority);
  document.getElementById('le-edit-enabled').checked = Boolean(entry.enabled);
  activateDialog(modal, { initialFocus: '#le-edit-title', label: 'Lore entry 편집' });
  document.getElementById('le-edit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const keys = document.getElementById('le-edit-keys').value.split(',').map(k => k.trim()).filter(Boolean);
    try {
      await apiPut(`/lore-entries/${entry.id}`, {
        title: document.getElementById('le-edit-title').value,
        activation_keys: keys,
        content: document.getElementById('le-edit-content').value,
        priority: parseInt(document.getElementById('le-edit-priority').value),
        enabled: document.getElementById('le-edit-enabled').checked,
      });
      closeDialog(modal);
      showToast('항목이 수정되었습니다.', 'success');
      await showLoreEntries(entry.lorebook_id, resolveLorebookName(entry.lorebook_id));
    } catch (err) { showToast(`수정 실패: ${err.message}`, 'error', 5000); }
  });
}

// ━━━ [v1.1.0] AI Vibe Fill 모달 ━━━

/**
 * 로어북 AI 생성 모달을 표시한다.
 * 캐릭터(페르소나) 복수 선택 + 바이브 입력 + Provider/Model 선택 기능을 제공한다.
 */
async function showLoreVibeFillModal(lorebookId, bookName, signal) {
  const modal = document.getElementById('lb-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  modal.innerHTML = '<div class="modal-content card"><p style="color: var(--text-secondary);">로딩 중...</p></div>';

  try {
    // 병렬로 페르소나, 프로바이더, 모델 프로필 목록 로드 (PROV-H11)
    const [personas, allProviders, modelProfiles] = await Promise.all([
      apiGet('/personas', { signal }),
      apiGet('/providers', { signal }),
      apiGet('/model-profiles', { signal }).catch(() => []),
    ]);
    if (signal?.aborted || !modal.isConnected) return;

    const providers = allProviders.filter(p => p.enabled !== false);
    const providerModels = {};
    await Promise.all(providers.map(async (prov) => {
      try {
        const models = await apiGet(`/providers/${prov.id}/models`, { signal });
        providerModels[prov.id] = Array.isArray(models) ? models : [];
      } catch {
        providerModels[prov.id] = [];
      }
    }));
    if (signal?.aborted || !modal.isConnected) return;

    // 모달 UI 구성
    modal.innerHTML = `
      <div class="modal-content card" style="max-width: 700px; max-height: 85vh; overflow-y: auto;">
        <h3 class="card-title">AI 로어 엔트리 생성</h3>
        <p style="color: var(--text-secondary); margin-bottom: 1rem;">
          캐릭터를 선택하고 바이브를 입력하면 AI가 로어 엔트리를 자동 생성합니다.
        </p>
        <form id="lore-vf-form">
          <div class="form-group">
            <label>참조 캐릭터 (선택, 복수 가능)</label>
            <div style="max-height: 150px; overflow-y: auto; border: 1px solid var(--border); border-radius: 6px; padding: 0.5rem;">
              <div id="lore-vf-personas"></div>
            </div>
          </div>
          <div class="form-group">
            <label>바이브 텍스트</label>
            <textarea id="lore-vf-text" class="input" rows="4"
              placeholder="예: 중세 판타지 세계의 마법 아이템과 전설적인 장소들"
            ></textarea>
          </div>
          <div class="form-group" id="lore-vf-profile-group" style="display: none;">
            <label for="lore-vf-model-profile">저장된 모델 프로필 빠른 선택 (선택)</label>
            <select id="lore-vf-model-profile" class="input">
              <option value="">직접 선택</option>
            </select>
          </div>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem;">
            <div class="form-group">
              <label>Provider</label>
              <select id="lore-vf-provider" class="input"></select>
            </div>
            <div class="form-group">
              <label>Model</label>
              <select id="lore-vf-model" class="input">
                <option value="">Provider를 선택하세요</option>
              </select>
            </div>
          </div>
          <div id="lore-vf-empty-shortcut" style="display: none; margin-bottom: 1rem;">
            <span class="text-secondary" style="font-size: 0.8rem;">사용 가능한 활성 공급자가 없습니다.</span>
            <button type="button" class="btn btn-sm" id="btn-lore-vf-go-providers" style="margin-left: 6px;">공급자 설정으로 이동</button>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-primary" id="lore-vf-submit">생성</button>
            <button type="button" class="btn" data-action="closeModal" data-modal-id="lb-modal">취소</button>
          </div>
        </form>
        <div id="lore-vf-result" style="margin-top: 1rem; display: none;"></div>
      </div>
    `;
    activateDialog(modal, { initialFocus: '#lore-vf-text', label: 'Lore Vibe draft 생성' });

    // Provider 변경 시 Model 목록 갱신
    const provSelect = document.getElementById('lore-vf-provider');
    const personaContainer = document.getElementById('lore-vf-personas');
    if (!personas.length) personaContainer.textContent = '페르소나가 없습니다. 먼저 캐릭터를 생성하세요.';
    for (const persona of personas) {
      const label = document.createElement('label');
      const checkbox = document.createElement('input'); checkbox.type = 'checkbox';
      checkbox.className = 'lore-vf-persona'; checkbox.value = persona.id;
      label.append(checkbox, document.createTextNode(` ${persona.name} ${persona.occupation || ''}`));
      personaContainer.appendChild(label);
    }
    for (const provider of providers) {
      const option = document.createElement('option'); option.value = provider.id;
      option.textContent = `${provider.name} (${provider.provider_kind})`; provSelect.appendChild(option);
    }
    if (providers.length === 0) {
      document.getElementById('lore-vf-empty-shortcut').style.display = 'block';
      document.getElementById('btn-lore-vf-go-providers').addEventListener('click', () => {
        closeDialog(modal);
        document.dispatchEvent(new CustomEvent('chitchat:navigate-settings', { detail: { tab: 'providers' } }));
      });
    }
    const defaultProviderId = getState('defaultProviderId');
    if (defaultProviderId && providers.some(p => p.id === defaultProviderId)) {
      provSelect.value = defaultProviderId;
    }
    const modelSelect = document.getElementById('lore-vf-model');
    const updateModels = (preferredModelId = '') => {
      const models = providerModels[provSelect.value] || [];
      populateModelSelect(modelSelect, models);
      if (preferredModelId) {
        if (![...modelSelect.options].some(opt => opt.value === preferredModelId)) {
          const opt = document.createElement('option');
          opt.value = preferredModelId;
          opt.textContent = preferredModelId;
          modelSelect.prepend(opt);
        }
        modelSelect.value = preferredModelId;
      }
    };
    provSelect.addEventListener('change', () => updateModels());
    if (providers.length > 0) updateModels();

    const enabledProviderIds = new Set(providers.map(p => p.id));
    const usableProfiles = (modelProfiles || []).filter(mp => enabledProviderIds.has(mp.provider_profile_id));
    if (usableProfiles.length > 0) {
      const profileGroup = document.getElementById('lore-vf-profile-group');
      const profileSelect = document.getElementById('lore-vf-model-profile');
      profileGroup.style.display = 'block';
      for (const mp of usableProfiles) {
        const opt = document.createElement('option');
        opt.value = mp.id;
        opt.textContent = `${mp.name} (${mp.model_id})`;
        profileSelect.appendChild(opt);
      }
      profileSelect.addEventListener('change', () => {
        const chosen = usableProfiles.find(mp => mp.id === profileSelect.value);
        if (!chosen) return;
        provSelect.value = chosen.provider_profile_id;
        updateModels(chosen.model_id);
      });
    }

    // 제출 핸들러
    document.getElementById('lore-vf-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const vibeText = document.getElementById('lore-vf-text').value.trim();
      if (!vibeText) { showToast('바이브 텍스트를 입력하세요.', 'warning'); return; }
      const modelId = modelSelect.value;
      if (!modelId) { showToast('모델을 선택하세요.', 'warning'); return; }

      const personaIds = [...document.querySelectorAll('.lore-vf-persona:checked')].map(cb => cb.value);
      const submitBtn = document.getElementById('lore-vf-submit');
      submitBtn.disabled = true;
      submitBtn.textContent = '생성 중...';

      try {
        const draft = await apiPost(`/lorebooks/${lorebookId}/vibe-fill`, {
          vibe_text: vibeText,
          persona_ids: personaIds,
          provider_profile_id: provSelect.value,
          model_id: modelId,
        });

        const entries = Array.isArray(draft.entries) ? draft.entries : [];
        const resultEl = document.getElementById('lore-vf-result');
        resultEl.style.display = 'block';
        resultEl.innerHTML = `
          <div class="card" style="background: var(--surface-elevated);">
            <div class="vf-draft-header">
              <div>
                <h4 style="margin: 0;">생성 draft ${entries.length}개</h4>
                <p class="text-secondary" style="margin: 0.25rem 0 0; font-size: 0.85rem;">저장할 항목을 선택하고 전체 내용을 검토한 뒤 승인하세요.</p>
              </div>
              <label class="vf-select-all">
                <input type="checkbox" id="lore-vf-select-all" checked>
                <span>전체 선택 (<span id="lore-vf-selected-count">${entries.length}</span>/${entries.length})</span>
              </label>
            </div>
            <div class="vf-draft-list" id="lore-vf-draft-list">
              ${entries.map((entry) => {
                const text = String(entry.content || '');
                const preview = text.length > 100 ? `${text.substring(0, 100)}...` : text;
                const keys = Array.isArray(entry.activation_keys) ? entry.activation_keys.join(', ') : '';
                return `
                  <div class="vf-draft-item">
                    <div class="vf-draft-row">
                      <input type="checkbox" class="lore-vf-draft-check" checked>
                      <div class="vf-draft-body">
                        <div class="vf-draft-title">
                          <strong>${escapeHtml(entry.title)}</strong>
                          <span class="text-secondary" style="font-size: 0.8rem;">[${escapeHtml(keys)}]</span>
                        </div>
                        <details class="vf-preview-details">
                          <summary class="vf-preview-summary">${escapeHtml(preview)}</summary>
                          <div class="vf-full-content">${escapeHtml(text)}</div>
                        </details>
                      </div>
                    </div>
                  </div>
                `;
              }).join('')}
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-primary" id="lore-vf-approve">선택 항목 저장 (${entries.length}/${entries.length})</button>
            </div>
          </div>
        `;
        const selectAllEl = document.getElementById('lore-vf-select-all');
        const countEl = document.getElementById('lore-vf-selected-count');
        const approveBtn = document.getElementById('lore-vf-approve');
        const getChecks = () => [...resultEl.querySelectorAll('.lore-vf-draft-check')];
        getChecks().forEach((cb, idx) => {
          cb.dataset.index = String(idx);
          cb.setAttribute('aria-label', `${String(entries[idx]?.title || '')} 선택`);
        });
        const syncSelection = () => {
          const checks = getChecks();
          const selectedCount = checks.filter(cb => cb.checked).length;
          countEl.textContent = String(selectedCount);
          selectAllEl.checked = checks.length > 0 && selectedCount === checks.length;
          selectAllEl.indeterminate = selectedCount > 0 && selectedCount < checks.length;
          approveBtn.disabled = selectedCount === 0;
          approveBtn.textContent = `선택 항목 저장 (${selectedCount}/${entries.length})`;
        };
        selectAllEl.addEventListener('change', () => {
          const checked = selectAllEl.checked;
          for (const cb of getChecks()) cb.checked = checked;
          syncSelection();
        });
        document.getElementById('lore-vf-draft-list').addEventListener('change', (ev) => {
          if (ev.target.classList.contains('lore-vf-draft-check')) syncSelection();
        });
        approveBtn.addEventListener('click', async () => {
          const selectedEntries = getChecks()
            .filter(cb => cb.checked)
            .map(cb => entries[Number(cb.dataset.index)])
            .filter(Boolean);
          if (selectedEntries.length === 0) {
            showToast('저장할 항목을 최소 1개 선택하세요.', 'warning');
            return;
          }
          approveBtn.disabled = true;
          try {
            const saved = await apiPost(`/lorebooks/${lorebookId}/vibe-fill/approve`, {
              request_id: crypto.randomUUID(),
              entries: selectedEntries,
            });
            showToast(`${saved.length}개 로어 엔트리를 저장했습니다.`, 'success');
            await showLoreEntries(lorebookId, bookName);
            closeDialog(modal);
          } catch (err) {
            showToast(`저장 실패: ${err.message}`, 'error', 5000);
            syncSelection();
          }
        });
        showToast('로어 draft가 생성되었습니다.', 'info');
      } catch (err) {
        showToast(`생성 실패: ${err.message}`, 'error', 5000);
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = '생성';
      }
    });

  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !modal.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    modal.innerHTML = '<div class="modal-content card"><p class="session-empty">데이터를 불러올 수 없습니다</p></div>';
  }
}

async function deleteLoreEntry(entryId, lorebookId, bookName) {
  if (!confirm('이 항목을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/lore-entries/${entryId}`);
    showToast('항목이 삭제되었습니다.', 'success');
    await showLoreEntries(lorebookId, bookName);
  } catch (err) { showToast(`삭제 실패: ${err.message}`, 'error', 5000); }
}
