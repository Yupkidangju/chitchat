// frontend/js/pages/chat_profiles.js
// [v1.0.0] 채팅 프로필 관리 페이지
//
// ModelProfile + AI Persona + Lorebook + Worldbook 조합으로 ChatProfile을 구성한다.
// ChatProfile이 있어야 채팅 세션을 생성할 수 있다.

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';

// 편집 모달에 기존 ChatProfile 데이터를 전달하기 위한 캐시
let chatProfileById = new Map();

function navigateToSettingsTab(tab) {
  document.dispatchEvent(new CustomEvent('chitchat:navigate-settings', { detail: { tab } }));
}

/**
 * 채팅 프로필 페이지를 렌더링한다.
 * @param {HTMLElement} container - #page-container
 */
export async function renderChatProfiles(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">채팅 프로필</h2>
        <button class="btn btn-primary" id="btn-add-chat-profile">+ 새 채팅 프로필</button>
      </div>
      <div id="chat-profile-list">
        <p style="color: var(--text-secondary);">로딩 중...</p>
      </div>
    </div>
    <div id="cp-form-modal" class="modal" style="display: none;"></div>
  `;

  await loadChatProfiles(signal);
  if (signal?.aborted) return;

  document.getElementById('btn-add-chat-profile').addEventListener('click', () => {
    showChatProfileForm(null, signal);
  });

  // [v1.1.1] 이벤트 위임 — data-action 기반 핸들러
  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'editChatProfile': {
        const profile = chatProfileById.get(actionId);
        if (profile) showChatProfileForm(profile, signal);
        break;
      }
      case 'deleteChatProfile': deleteChatProfile(actionId); break;
      case 'goToTab': {
        const tab = el.dataset.tab;
        if (tab) navigateToSettingsTab(tab);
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

/**
 * ChatProfile 목록을 로드한다.
 */
async function loadChatProfiles(signal) {
  const listEl = document.getElementById('chat-profile-list');
  if (!listEl) return;
  try {
    const profiles = await apiGet('/chat-profiles', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    chatProfileById = new Map(profiles.map(p => [p.id, p]));
    if (profiles.length === 0) {
      listEl.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: var(--text-secondary);">
          <p style="font-size: 1.15rem; color: var(--text-primary); margin-bottom: 0.4rem;">채팅 프로필이 없습니다</p>
          <p>공급자, 모델 프로필, AI 페르소나를 준비한 뒤 채팅 프로필을 만드세요.</p>
          <div class="empty-shortcuts">
            <button type="button" class="btn btn-sm" data-action="goToTab" data-tab="providers">공급자 설정</button>
            <button type="button" class="btn btn-sm" data-action="goToTab" data-tab="models">모델 설정</button>
            <button type="button" class="btn btn-sm" data-action="goToTab" data-tab="personas">페르소나</button>
          </div>
        </div>
      `;
      return;
    }

    listEl.innerHTML = profiles.map(p => `
      <div class="profile-card">
        <div class="profile-info">
          <strong>${escapeHtml(p.name)}</strong>
          <span class="text-secondary" style="font-size: 0.8rem;">
            AI: ${p.ai_persona_ids.length}명 · LB: ${p.lorebook_ids.length} · WB: ${p.worldbook_ids.length}
          </span>
        </div>
        <div class="profile-actions">
          <button class="btn btn-sm" data-action="editChatProfile">편집</button>
          <button class="btn btn-sm btn-danger" data-action="deleteChatProfile">삭제</button>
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
 * ChatProfile 생성/수정 폼을 표시한다.
 */
async function showChatProfileForm(existing = null, signal) {
  const modal = document.getElementById('cp-form-modal');
  if (!modal) return;
  modal.style.display = 'flex';

  // 의존 데이터 병렬 로드
  let [modelProfiles, personas, lorebooks, worldbooks] = [[], [], [], []];
  try {
    [modelProfiles, personas, lorebooks, worldbooks] = await Promise.all([
      apiGet('/model-profiles', { signal }),
      apiGet('/personas', { signal }),
      apiGet('/lorebooks', { signal }),
      apiGet('/worldbooks', { signal }),
    ]);
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted) return;
  }
  if (signal?.aborted || !modal.isConnected) return;

  modal.innerHTML = `
    <div class="modal-content card" style="max-height: 85vh; overflow-y: auto;">
      <h3 class="card-title">${existing ? '채팅 프로필 수정' : '새 채팅 프로필 추가'}</h3>
      <form id="chat-profile-form">
        <div class="form-group">
          <label>프로필 이름</label>
          <input type="text" id="cp-name" class="input" placeholder="예: 유리와의 대화" required>
        </div>
        <div class="form-group">
          <label>모델 프로필</label>
          <select id="cp-model" class="input">
            <option value="">선택하세요</option>
          </select>
        </div>
        <div class="form-group">
          <label>AI 페르소나 (다중 선택)</label>
          <div id="cp-personas" class="checkbox-group"></div>
        </div>
        <div class="form-group">
          <label>로어북 (다중 선택)</label>
          <div id="cp-lorebooks" class="checkbox-group"></div>
        </div>
        <div class="form-group">
          <label>월드북 (다중 선택)</label>
          <div id="cp-worldbooks" class="checkbox-group"></div>
        </div>
        <div class="form-group">
          <label>시스템 베이스 프롬프트</label>
          <textarea id="cp-system-base" class="input" rows="4" placeholder="시스템 기본 지시사항..."></textarea>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-submit-chat-profile">${existing ? '수정' : '생성'}</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="cp-form-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  const modelSelect = document.getElementById('cp-model');
  for (const model of modelProfiles) {
    const option = document.createElement('option'); option.value = model.id;
    option.textContent = `${model.name} (${model.model_id})`; modelSelect.appendChild(option);
  }
  if (modelProfiles.length === 0) {
    const hint = document.createElement('div');
    hint.style.marginTop = '6px';
    const msg = document.createElement('span');
    msg.className = 'text-secondary';
    msg.style.fontSize = '0.8rem';
    msg.textContent = '모델 프로필이 없습니다.';
    const goBtn = document.createElement('button');
    goBtn.type = 'button';
    goBtn.className = 'btn btn-sm';
    goBtn.style.marginLeft = '6px';
    goBtn.textContent = '모델 설정으로 이동';
    goBtn.addEventListener('click', () => {
      closeDialog(modal);
      navigateToSettingsTab('models');
    });
    hint.append(msg, goBtn);
    modelSelect.parentElement.appendChild(hint);
  }
  const selectedPersonas = new Set(existing?.ai_persona_ids || []);
  const selectedLorebooks = new Set(existing?.lorebook_ids || []);
  const selectedWorldbooks = new Set(existing?.worldbook_ids || []);
  // PROV-M06: 비활성 AI 페르소나는 신규 선택에서 제외(422 방지), 기존 편집 중 선택된 항목만 경고 라벨로 표시
  const selectablePersonas = personas.filter(p => p.enabled !== false || selectedPersonas.has(p.id));
  const populateChecks = (id, items, selectedSet, emptyShortcut = null) => {
    const target = document.getElementById(id);
    if (!items.length) {
      const text = document.createElement('p');
      text.className = 'text-secondary';
      text.textContent = '선택 가능한 항목이 없습니다';
      target.appendChild(text);
      if (emptyShortcut) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-sm';
        btn.style.marginTop = '6px';
        btn.textContent = emptyShortcut.label;
        btn.addEventListener('click', () => {
          closeDialog(modal);
          navigateToSettingsTab(emptyShortcut.tab);
        });
        target.appendChild(btn);
      }
      return;
    }
    for (const item of items) {
      const label = document.createElement('label'); label.className = 'checkbox-item';
      const input = document.createElement('input'); input.type = 'checkbox'; input.value = item.id;
      input.checked = selectedSet.has(item.id);
      const disabledNote = item.enabled === false ? ' [비활성 - 선택 해제 필요]' : '';
      label.append(input, document.createTextNode(` ${item.name}${disabledNote}`)); target.appendChild(label);
    }
  };
  populateChecks('cp-personas', selectablePersonas, selectedPersonas, { label: '페르소나 생성하러 가기', tab: 'personas' });
  populateChecks('cp-lorebooks', lorebooks, selectedLorebooks);
  populateChecks('cp-worldbooks', worldbooks, selectedWorldbooks);
  document.getElementById('cp-name').value = existing?.name || '';
  if (existing?.model_profile_id) modelSelect.value = existing.model_profile_id;
  else if (modelProfiles.length === 1) modelSelect.value = modelProfiles[0].id;
  document.getElementById('cp-system-base').value = existing?.system_base || '';
  activateDialog(modal, { initialFocus: '#cp-name', label: existing ? 'Chat profile 편집' : 'Chat profile 생성' });

  // 폼 제출
  let submitting = false;
  document.getElementById('chat-profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (submitting) return;
    const modelId = modelSelect.value;
    if (!modelId) {
      showToast('모델 프로필을 선택해주세요.', 'warning');
      return;
    }

    // 체크박스에서 선택된 ID 수집
    const getChecked = (containerId) =>
      [...document.querySelectorAll(`#${containerId} input[type="checkbox"]:checked`)]
        .map(cb => cb.value);

    const aiPersonaIds = getChecked('cp-personas');
    if (aiPersonaIds.length === 0) {
      showToast('AI 페르소나를 최소 1명 선택해주세요.', 'warning');
      return;
    }

    const defaultPromptOrder = JSON.stringify([
      { kind: 'system_base', enabled: true, order_index: 0 },
      { kind: 'ai_persona', enabled: true, order_index: 10 },
      { kind: 'worldbook', enabled: true, order_index: 20 },
      { kind: 'lorebook', enabled: true, order_index: 30 },
      { kind: 'user_persona', enabled: true, order_index: 40 },
      { kind: 'chat_history', enabled: true, order_index: 50 },
      { kind: 'current_input', enabled: true, order_index: 60 },
    ]);

    const body = {
      name: document.getElementById('cp-name').value,
      model_profile_id: modelId,
      ai_persona_ids: aiPersonaIds,
      lorebook_ids: getChecked('cp-lorebooks'),
      worldbook_ids: getChecked('cp-worldbooks'),
      prompt_order_json: existing?.prompt_order_json || defaultPromptOrder,
      system_base: document.getElementById('cp-system-base').value,
    };

    const submitBtn = document.getElementById('btn-submit-chat-profile');
    submitting = true;
    submitBtn.disabled = true;
    submitBtn.textContent = existing ? '수정 중...' : '생성 중...';

    try {
      if (existing) {
        await apiPut(`/chat-profiles/${existing.id}`, body);
        showToast('채팅 프로필이 수정되었습니다.', 'success');
      } else {
        await apiPost('/chat-profiles', body);
        showToast('채팅 프로필이 생성되었습니다.', 'success');
      }
      closeDialog(modal);
      await loadChatProfiles();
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

async function deleteChatProfile(id) {
  if (!confirm('이 채팅 프로필을 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/chat-profiles/${id}`);
    showToast('채팅 프로필이 삭제되었습니다.', 'success');
    await loadChatProfiles();
  } catch (err) {
    showToast(`삭제 실패: ${err.message}`, 'error', 5000);
  }
}
