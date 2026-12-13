// frontend/js/pages/worldbooks.js
// [v1.1.0] 월드북 관리 페이지
//
// Worldbook CRUD + WorldEntry 관리 + AI Vibe Fill 생성 + 수동 편집 UI.
// [v1.1.0 변경사항]
// - AI 생성 모달: 캐릭터/로어북 복수 선택 + 카테고리 선택 + 바이브 입력 → 엔트리 자동 생성
// - 엔트리 편집 모달: 제목, 내용, 우선순위 필드 수정

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, populateModelSelect, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { getState } from '../store.js';

let worldbookById = new Map();
let activeWorldbookName = '';

function resolveWorldbookName(worldbookId, fallbackName = '') {
  return fallbackName || worldbookById.get(worldbookId)?.name || activeWorldbookName || '월드북';
}

/**
 * 월드북 페이지를 렌더링한다.
 */
export async function renderWorldbooks(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">월드북</h2>
        <button class="btn btn-primary" id="btn-add-worldbook">+ 새 월드북</button>
      </div>
      <div id="worldbook-list">
        <p style="color: var(--text-secondary);">로딩 중...</p>
      </div>
    </div>
    <div id="wb-detail" class="card" style="display: none; margin-top: 1rem;"></div>
    <div id="wb-modal" class="modal" style="display: none;"></div>
  `;

  await loadWorldbooks(signal);
  if (signal?.aborted) return;

  document.getElementById('btn-add-worldbook').addEventListener('click', () => {
    showWorldbookCreateModal();
  });

  // [v1.1.1] 이벤트 위임 — data-action 기반 핸들러
  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'showWorldEntries': showWorldEntries(actionId, el.dataset.extra1, signal); break;
      case 'editWorldbook': {
        const book = worldbookById.get(actionId);
        if (book) showWorldbookCreateModal(book);
        break;
      }
      case 'deleteWorldbook': deleteWorldbook(actionId); break;
      case 'showWorldVibeFillModal': showWorldVibeFillModal(actionId, el.dataset.extra1, signal); break;
      case 'showWorldEntryForm': showWorldEntryForm(actionId, el.dataset.extra1); break;
      case 'deleteWorldEntry': deleteWorldEntry(actionId, el.dataset.extra1, el.dataset.extra2); break;
      case 'showWorldEntryEditModal': {
        apiGet(`/worldbooks/entries/${actionId}`, { signal })
          .then(entry => {
            if (!signal?.aborted) showWorldEntryEditModal(entry);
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

async function loadWorldbooks(signal) {
  const listEl = document.getElementById('worldbook-list');
  if (!listEl) return;
  try {
    const books = await apiGet('/worldbooks', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    worldbookById = new Map(books.map(b => [b.id, b]));
    if (books.length === 0) {
      listEl.innerHTML = '<div style="text-align: center; padding: 2rem; color: var(--text-secondary);"><p>월드북이 없습니다</p></div>';
      return;
    }
    listEl.innerHTML = books.map(b => `
      <div class="profile-card">
        <div class="profile-info" style="cursor: pointer;" data-action="showWorldEntries">
          <strong>${escapeHtml(b.name)}</strong>
          <span class="text-secondary" style="font-size: 0.8rem;">${escapeHtml(b.description || '설명 없음')}</span>
        </div>
        <div class="profile-actions">
          <button class="btn btn-sm" data-action="editWorldbook">편집</button>
          <button class="btn btn-sm btn-danger" data-action="deleteWorldbook">삭제</button>
        </div>
      </div>
    `).join('');
    listEl.querySelectorAll('.profile-card').forEach((card, index) => {
      const book = books[index];
      card.dataset.id = book.id;
      const info = card.querySelector('[data-action="showWorldEntries"]');
      info.dataset.id = book.id;
      info.dataset.extra1 = book.name;
      card.querySelector('[data-action="editWorldbook"]').dataset.id = book.id;
      card.querySelector('[data-action="deleteWorldbook"]').dataset.id = book.id;
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

function showWorldbookCreateModal(existing = null) {
  const modal = document.getElementById('wb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">${existing ? '월드북 편집' : '새 월드북'}</h3>
      <form id="wb-create-form">
        <div class="form-group">
          <label for="wb-name">이름</label>
          <input type="text" id="wb-name" class="input" required>
        </div>
        <div class="form-group">
          <label for="wb-desc">설명</label>
          <textarea id="wb-desc" class="input" rows="2"></textarea>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="wb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  document.getElementById('wb-name').value = existing?.name || '';
  document.getElementById('wb-desc').value = existing?.description || '';
  activateDialog(modal, { initialFocus: '#wb-name', label: existing ? 'Worldbook 편집' : 'Worldbook 생성' });
  document.getElementById('wb-create-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {
      name: document.getElementById('wb-name').value,
      description: document.getElementById('wb-desc').value,
    };
    try {
      if (existing) {
        await apiPut(`/worldbooks/${existing.id}`, body);
        showToast('월드북이 수정되었습니다.', 'success');
      } else {
        await apiPost('/worldbooks', body);
        showToast('월드북이 생성되었습니다.', 'success');
      }
      closeDialog(modal);
      await loadWorldbooks();
    } catch (err) { showToast(`오류: ${err.message}`, 'error', 5000); }
  });
}

async function deleteWorldbook(id) {
  if (!confirm('이 월드북을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/worldbooks/${id}`);
    showToast('월드북이 삭제되었습니다.', 'success');
    await loadWorldbooks();
    document.getElementById('wb-detail').style.display = 'none';
  } catch (err) { showToast(`삭제 실패: ${err.message}`, 'error', 5000); }
}

/**
 * [v1.1.0] 월드북의 WorldEntry 목록을 표시한다.
 * AI 생성 버튼과 엔트리별 편집/삭제 버튼을 포함한다.
 */
async function showWorldEntries(worldbookId, bookName, signal) {
  const resolvedName = resolveWorldbookName(worldbookId, bookName);
  activeWorldbookName = resolvedName;
  const detail = document.getElementById('wb-detail');
  if (!detail) return;
  detail.style.display = 'block';
  detail.innerHTML = '<p style="color: var(--text-secondary);">로딩 중...</p>';

  try {
    const entries = await apiGet(`/worldbooks/${worldbookId}/entries`, { signal });
    if (signal?.aborted || !detail.isConnected) return;
    let html = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
        <h3 class="card-title" style="margin: 0;">${escapeHtml(resolvedName)} 항목</h3>
        <div style="display: flex; gap: 0.5rem;">
          <button class="btn btn-primary btn-sm" data-action="showWorldVibeFillModal">AI 생성</button>
          <button class="btn btn-sm" data-action="showWorldEntryForm">+ 수동 추가</button>
        </div>
      </div>
    `;

    if (entries.length === 0) {
      html += '<p class="text-secondary">항목이 없습니다. "AI 생성"으로 세계관 엔트리를 자동 생성하세요.</p>';
    } else {
      html += entries.map(e => `
        <div class="entry-item">
          <div style="display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap;">
            <strong>${escapeHtml(e.title)}</strong>
            ${e.category ? `<span class="badge">${escapeHtml(getCategoryLabel(e.category))}</span>` : ''}
          </div>
          <div class="text-secondary" style="font-size: 0.8rem; margin: 0.25rem 0;">${escapeHtml(e.content.substring(0, 120))}${e.content.length > 120 ? '...' : ''}</div>
          <div style="display: flex; gap: 0.5rem; margin-top: 0.25rem;">
            <button class="btn btn-sm" data-action="showWorldEntryEditModal">편집</button>
            <button class="btn btn-sm btn-danger" data-action="deleteWorldEntry">삭제</button>
          </div>
        </div>
      `).join('');
    }
    detail.innerHTML = html;
    const vibeButton = detail.querySelector('[data-action="showWorldVibeFillModal"]');
    vibeButton.dataset.id = worldbookId;
    vibeButton.dataset.extra1 = resolvedName;
    const addEntryButton = detail.querySelector('[data-action="showWorldEntryForm"]');
    addEntryButton.dataset.id = worldbookId;
    addEntryButton.dataset.extra1 = resolvedName;
    detail.querySelectorAll('.entry-item').forEach((item, index) => {
      const entry = entries[index];
      item.querySelector('[data-action="showWorldEntryEditModal"]').dataset.id = entry.id;
      const remove = item.querySelector('[data-action="deleteWorldEntry"]');
      remove.dataset.id = entry.id;
      remove.dataset.extra1 = worldbookId;
      remove.dataset.extra2 = resolvedName;
    });
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !detail.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    detail.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

// ━━━ 수동 엔트리 추가 모달 ━━━

function getCategoryLabel(key) {
  if (!key) return '';
  const found = WORLD_CATEGORIES.find(c => c.key === key);
  return found ? found.label : String(key);
}

function populateCategorySelect(selectEl, selectedValue = '') {
  const options = [];
  const emptyOpt = document.createElement('option');
  emptyOpt.value = '';
  emptyOpt.textContent = '분류 없음';
  options.push(emptyOpt);

  for (const cat of WORLD_CATEGORIES) {
    const opt = document.createElement('option');
    opt.value = cat.key;
    opt.textContent = `${cat.label} (${cat.key})`;
    options.push(opt);
  }
  if (selectedValue && !WORLD_CATEGORIES.some(cat => cat.key === selectedValue)) {
    const customOpt = document.createElement('option');
    customOpt.value = selectedValue;
    customOpt.textContent = selectedValue;
    options.push(customOpt);
  }
  selectEl.replaceChildren(...options);
  selectEl.value = selectedValue || '';
}

function showWorldEntryForm(worldbookId, bookName = '월드북') {
  const modal = document.getElementById('wb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">새 월드 항목</h3>
      <form id="we-form">
        <div class="form-group"><label for="we-title">제목</label><input type="text" id="we-title" class="input" required></div>
        <div class="form-group"><label for="we-category">카테고리</label><select id="we-category" class="input"></select></div>
        <div class="form-group"><label for="we-content">내용</label><textarea id="we-content" class="input" rows="4"></textarea></div>
        <div class="form-group"><label for="we-priority">우선순위</label><input type="number" id="we-priority" class="input" value="100" min="0" max="1000"></div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">추가</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="wb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  populateCategorySelect(document.getElementById('we-category'), '');
  activateDialog(modal, { initialFocus: '#we-title', label: 'World entry 생성' });
  document.getElementById('we-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiPost(`/worldbooks/${worldbookId}/entries`, {
        title: document.getElementById('we-title').value,
        category: document.getElementById('we-category').value,
        content: document.getElementById('we-content').value,
        priority: parseInt(document.getElementById('we-priority').value, 10),
        enabled: true,
      });
      closeDialog(modal);
      await showWorldEntries(worldbookId, resolveWorldbookName(worldbookId, bookName));
    } catch (err) { showToast(`오류: ${err.message}`, 'error', 5000); }
  });
}

// ━━━ [v1.1.0] 엔트리 편집 모달 ━━━

/**
 * WorldEntry 편집 모달을 표시한다.
 * @param {object} entry - WorldEntryResponse 객체
 */
function showWorldEntryEditModal(entry) {
  const modal = document.getElementById('wb-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card">
      <h3 class="card-title">월드 항목 편집</h3>
      <form id="we-edit-form">
        <div class="form-group">
          <label for="we-edit-title">제목</label>
          <input type="text" id="we-edit-title" class="input" required>
        </div>
        <div class="form-group">
          <label for="we-edit-category">카테고리</label>
          <select id="we-edit-category" class="input"></select>
        </div>
        <div class="form-group">
          <label for="we-edit-content">내용</label>
          <textarea id="we-edit-content" class="input" rows="6"></textarea>
        </div>
        <div class="form-group">
          <label for="we-edit-priority">우선순위</label>
          <input type="number" id="we-edit-priority" class="input" min="0" max="1000">
        </div>
        <div class="form-group">
          <label style="display: flex; align-items: center; gap: 0.5rem;">
            <input type="checkbox" id="we-edit-enabled">
            활성화
          </label>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary">저장</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="wb-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  document.getElementById('we-edit-title').value = entry.title;
  populateCategorySelect(document.getElementById('we-edit-category'), entry.category || '');
  document.getElementById('we-edit-content').value = entry.content;
  document.getElementById('we-edit-priority').value = String(entry.priority);
  document.getElementById('we-edit-enabled').checked = Boolean(entry.enabled);
  activateDialog(modal, { initialFocus: '#we-edit-title', label: 'World entry 편집' });
  document.getElementById('we-edit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiPut(`/world-entries/${entry.id}`, {
        title: document.getElementById('we-edit-title').value,
        category: document.getElementById('we-edit-category').value,
        content: document.getElementById('we-edit-content').value,
        priority: parseInt(document.getElementById('we-edit-priority').value, 10),
        enabled: document.getElementById('we-edit-enabled').checked,
      });
      closeDialog(modal);
      showToast('항목이 수정되었습니다.', 'success');
      await showWorldEntries(entry.worldbook_id, resolveWorldbookName(entry.worldbook_id));
    } catch (err) { showToast(`수정 실패: ${err.message}`, 'error', 5000); }
  });
}

// ━━━ [v1.1.0] AI Vibe Fill 모달 ━━━

// 세계관 카테고리 정의 (domain/vibe_fill.py의 WORLD_CATEGORIES와 동기화)
const WORLD_CATEGORIES = [
  { key: 'history', label: '역사', desc: '주요 사건, 전쟁, 전환점' },
  { key: 'geography', label: '지리', desc: '대륙, 지형, 기후, 지역' },
  { key: 'factions', label: '세력/국가', desc: '국가, 조직, 파벌' },
  { key: 'races', label: '종족', desc: '종족과 특성, 문화적 차이' },
  { key: 'magic_tech', label: '마법/기술', desc: '마법 체계, 기술 수준' },
  { key: 'economy', label: '경제', desc: '화폐, 교역, 자원' },
  { key: 'religion', label: '종교/신화', desc: '신앙, 신, 의식' },
  { key: 'dungeons', label: '던전/위험지대', desc: '위험한 장소, 금지 구역' },
  { key: 'culture', label: '일상/문화', desc: '생활, 축제, 풍습' },
  { key: 'rules', label: '규칙/법칙', desc: '물리 법칙, 특수 규칙' },
];

/**
 * 월드북 AI 생성 모달을 표시한다.
 * 캐릭터/로어북 복수 선택 + 카테고리 선택 + 바이브 입력 + Provider/Model 선택.
 */
async function showWorldVibeFillModal(worldbookId, bookName, signal) {
  const modal = document.getElementById('wb-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  modal.innerHTML = '<div class="modal-content card"><p style="color: var(--text-secondary);">로딩 중...</p></div>';

  try {
    // 병렬로 페르소나, 로어북, 프로바이더, 모델 프로필 목록 로드 (PROV-H11)
    const [personas, lorebooks, allProviders, modelProfiles] = await Promise.all([
      apiGet('/personas', { signal }),
      apiGet('/lorebooks', { signal }),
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

    modal.innerHTML = `
      <div class="modal-content card" style="max-width: 700px; max-height: 85vh; overflow-y: auto;">
        <h3 class="card-title">AI 세계관 엔트리 생성</h3>
        <p style="color: var(--text-secondary); margin-bottom: 1rem;">
          캐릭터/로어북을 참조하고 카테고리를 선택하면 AI가 세계관 엔트리를 자동 생성합니다.
          <br><span class="text-secondary" style="font-size: 0.8rem;">카테고리는 2~3개씩 나눠 여러 번 호출되므로 시간이 걸릴 수 있습니다.</span>
        </p>
        <form id="world-vf-form">
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem;">
            <div class="form-group">
              <label>참조 캐릭터 (선택)</label>
              <div style="max-height: 120px; overflow-y: auto; border: 1px solid var(--border); border-radius: 6px; padding: 0.5rem;">
                <div id="world-vf-personas"></div>
              </div>
            </div>
            <div class="form-group">
              <label>참조 로어북 (선택)</label>
              <div style="max-height: 120px; overflow-y: auto; border: 1px solid var(--border); border-radius: 6px; padding: 0.5rem;">
                <div id="world-vf-lorebooks"></div>
              </div>
            </div>
          </div>
          <div class="form-group">
            <label>생성 카테고리</label>
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0; max-height: 200px; overflow-y: auto; border: 1px solid var(--border); border-radius: 6px; padding: 0.5rem;">
              <div id="world-vf-categories"></div>
            </div>
          </div>
          <div class="form-group">
            <label>바이브 텍스트</label>
            <textarea id="world-vf-text" class="input" rows="3"
              placeholder="예: 어둠의 마법이 지배하는 황폐한 대륙, 빛을 되찾으려는 저항 세력"
            ></textarea>
          </div>
          <div class="form-group" id="world-vf-profile-group" style="display: none;">
            <label for="world-vf-model-profile">저장된 모델 프로필 빠른 선택 (선택)</label>
            <select id="world-vf-model-profile" class="input">
              <option value="">직접 선택</option>
            </select>
          </div>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem;">
            <div class="form-group">
              <label>Provider</label>
              <select id="world-vf-provider" class="input"></select>
            </div>
            <div class="form-group">
              <label>Model</label>
              <select id="world-vf-model" class="input">
                <option value="">Provider를 선택하세요</option>
              </select>
            </div>
          </div>
          <div id="world-vf-empty-shortcut" style="display: none; margin-bottom: 1rem;">
            <span class="text-secondary" style="font-size: 0.8rem;">사용 가능한 활성 공급자가 없습니다.</span>
            <button type="button" class="btn btn-sm" id="btn-world-vf-go-providers" style="margin-left: 6px;">공급자 설정으로 이동</button>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-primary" id="world-vf-submit">생성</button>
            <button type="button" class="btn" data-action="closeModal" data-modal-id="wb-modal">취소</button>
          </div>
        </form>
        <div id="world-vf-result" style="margin-top: 1rem; display: none;"></div>
      </div>
    `;
    activateDialog(modal, { initialFocus: '#world-vf-text', label: 'World Vibe draft 생성' });

    // Provider 변경 시 Model 목록 갱신
    const provSelect = document.getElementById('world-vf-provider');
    const appendChecks = (targetId, items, className, labelFor) => {
      const target = document.getElementById(targetId);
      if (!items.length) target.textContent = '선택 가능한 항목이 없습니다.';
      for (const item of items) {
        const label = document.createElement('label'); const input = document.createElement('input');
        input.type = 'checkbox'; input.className = className; input.value = item.id ?? item.key;
        if (className === 'world-vf-category') input.checked = true;
        label.append(input, document.createTextNode(` ${labelFor(item)}`)); target.appendChild(label);
      }
    };
    appendChecks('world-vf-personas', personas, 'world-vf-persona', item => item.name);
    appendChecks('world-vf-lorebooks', lorebooks, 'world-vf-lorebook', item => item.name);
    appendChecks('world-vf-categories', WORLD_CATEGORIES, 'world-vf-category', item => `${item.label} ${item.desc}`);
    for (const provider of providers) {
      const option = document.createElement('option'); option.value = provider.id;
      option.textContent = `${provider.name} (${provider.provider_kind})`; provSelect.appendChild(option);
    }
    if (providers.length === 0) {
      document.getElementById('world-vf-empty-shortcut').style.display = 'block';
      document.getElementById('btn-world-vf-go-providers').addEventListener('click', () => {
        closeDialog(modal);
        document.dispatchEvent(new CustomEvent('chitchat:navigate-settings', { detail: { tab: 'providers' } }));
      });
    }
    const defaultProviderId = getState('defaultProviderId');
    if (defaultProviderId && providers.some(p => p.id === defaultProviderId)) {
      provSelect.value = defaultProviderId;
    }
    const modelSelect = document.getElementById('world-vf-model');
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
      const profileGroup = document.getElementById('world-vf-profile-group');
      const profileSelect = document.getElementById('world-vf-model-profile');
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
    document.getElementById('world-vf-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const vibeText = document.getElementById('world-vf-text').value.trim();
      if (!vibeText) { showToast('바이브 텍스트를 입력하세요.', 'warning'); return; }
      const modelId = modelSelect.value;
      if (!modelId) { showToast('모델을 선택하세요.', 'warning'); return; }

      const personaIds = [...document.querySelectorAll('.world-vf-persona:checked')].map(cb => cb.value);
      const lorebookIds = [...document.querySelectorAll('.world-vf-lorebook:checked')].map(cb => cb.value);
      const categoryKeys = [...document.querySelectorAll('.world-vf-category:checked')].map(cb => cb.value);

      if (categoryKeys.length === 0) { showToast('최소 1개 카테고리를 선택하세요.', 'warning'); return; }

      const submitBtn = document.getElementById('world-vf-submit');
      submitBtn.disabled = true;
      submitBtn.textContent = '생성 중... (카테고리 청크별 호출)';

      try {
        const draft = await apiPost(`/worldbooks/${worldbookId}/vibe-fill`, {
          vibe_text: vibeText,
          persona_ids: personaIds,
          lorebook_ids: lorebookIds,
          category_keys: categoryKeys,
          provider_profile_id: provSelect.value,
          model_id: modelId,
        });

        const entries = Array.isArray(draft.entries) ? draft.entries : [];
        const resultEl = document.getElementById('world-vf-result');
        resultEl.style.display = 'block';
        resultEl.innerHTML = `
          <div class="card" style="background: var(--surface-elevated);">
            <div class="vf-draft-header">
              <div>
                <h4 style="margin: 0;">생성 draft ${entries.length}개</h4>
                <p class="text-secondary" style="margin: 0.25rem 0 0; font-size: 0.85rem;">모든 category chunk가 완료됐습니다. 저장할 항목을 선택하고 내용을 검토한 뒤 승인하세요.</p>
              </div>
              <label class="vf-select-all">
                <input type="checkbox" id="world-vf-select-all" checked>
                <span>전체 선택 (<span id="world-vf-selected-count">${entries.length}</span>/${entries.length})</span>
              </label>
            </div>
            <div class="vf-draft-list" id="world-vf-draft-list">
              ${entries.map((entry) => {
                const text = String(entry.content || '');
                const preview = text.length > 100 ? `${text.substring(0, 100)}...` : text;
                return `
                  <div class="vf-draft-item">
                    <div class="vf-draft-row">
                      <input type="checkbox" class="world-vf-draft-check" checked>
                      <div class="vf-draft-body">
                        <div class="vf-draft-title">
                          <strong>${escapeHtml(entry.title)}</strong>
                          ${entry.category ? `<span class="badge">${escapeHtml(entry.category)}</span>` : ''}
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
              <button type="button" class="btn btn-primary" id="world-vf-approve">선택 항목 저장 (${entries.length}/${entries.length})</button>
            </div>
          </div>
        `;
        const selectAllEl = document.getElementById('world-vf-select-all');
        const countEl = document.getElementById('world-vf-selected-count');
        const approveBtn = document.getElementById('world-vf-approve');
        const getChecks = () => [...resultEl.querySelectorAll('.world-vf-draft-check')];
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
        document.getElementById('world-vf-draft-list').addEventListener('change', (ev) => {
          if (ev.target.classList.contains('world-vf-draft-check')) syncSelection();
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
            const saved = await apiPost(`/worldbooks/${worldbookId}/vibe-fill/approve`, {
              request_id: crypto.randomUUID(),
              entries: selectedEntries,
            });
            showToast(`${saved.length}개 세계관 엔트리를 저장했습니다.`, 'success');
            await showWorldEntries(worldbookId, bookName);
            closeDialog(modal);
          } catch (err) {
            showToast(`저장 실패: ${err.message}`, 'error', 5000);
            syncSelection();
          }
        });
        showToast('세계관 draft가 생성되었습니다.', 'info');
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

async function deleteWorldEntry(entryId, worldbookId, bookName) {
  if (!confirm('이 항목을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/world-entries/${entryId}`);
    showToast('항목이 삭제되었습니다.', 'success');
    await showWorldEntries(worldbookId, bookName);
  } catch (err) { showToast(`삭제 실패: ${err.message}`, 'error', 5000); }
}
