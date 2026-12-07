// frontend/js/pages/prompt_order.js
// 프롬프트 순서 편집 페이지 (MED-06 & FD-13 Zero-Emoji Chrome)
//
// - 활성/비활성 토글 + 필수 블록(system_base, current_input) 잠금
// - 위/아래 순서 조정 + 기본값 초기화 버튼

import { apiGet, apiPut, escapeHtml, showToast } from '../api.js';

const REQUIRED_BLOCK_KEYS = new Set(['system_base', 'current_input']);

const DEFAULT_PROMPT_BLOCKS = [
  { key: 'system_base', label: '시스템 베이스', enabled: true },
  { key: 'ai_persona', label: 'AI 페르소나', enabled: true },
  { key: 'worldbook', label: '월드북', enabled: true },
  { key: 'lorebook', label: '로어북', enabled: true },
  { key: 'user_persona', label: '사용자 페르소나', enabled: true },
  { key: 'chat_history', label: '대화 히스토리', enabled: true },
  { key: 'current_input', label: '현재 입력', enabled: true },
];

let currentBlockOrder = [];
let currentProfileId = '';

export async function renderPromptOrder(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <h2 class="card-title">프롬프트 순서</h2>
      <p class="text-secondary" style="margin-bottom: 1rem;">
        채팅 프로필의 프롬프트 블록 순서와 활성 여부를 설정합니다. 필수 블록은 비활성화할 수 없습니다.
      </p>
      <div class="form-group">
        <label for="po-profile-select">채팅 프로필 선택</label>
        <select id="po-profile-select" class="input">
          <option value="">선택하세요</option>
        </select>
      </div>
      <div id="po-blocks" style="margin-top: 1rem;"></div>
      <div id="po-actions" style="display: none; margin-top: 1rem; gap: 0.5rem;">
        <button type="button" class="btn btn-primary" id="btn-save-order">순서 저장</button>
        <button type="button" class="btn" id="btn-reset-order">기본값 초기화</button>
      </div>
    </div>
  `;

  try {
    const profiles = await apiGet('/chat-profiles', { signal });
    if (signal?.aborted) return;
    const select = document.getElementById('po-profile-select');
    profiles.forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = p.name;
      select.appendChild(opt);
    });
  } catch (error) {
    if (error.name === 'AbortError') return;
  }
  if (signal?.aborted) return;

  document.getElementById('po-profile-select').addEventListener('change', async (e) => {
    const profileId = e.target.value;
    if (!profileId) {
      currentProfileId = '';
      document.getElementById('po-blocks').innerHTML = '';
      document.getElementById('po-actions').style.display = 'none';
      return;
    }
    await loadPromptOrder(profileId, signal);
  });

  document.getElementById('btn-save-order').addEventListener('click', savePromptOrder);
  document.getElementById('btn-reset-order').addEventListener('click', () => {
    currentBlockOrder = DEFAULT_PROMPT_BLOCKS.map(block => ({ ...block }));
    renderBlocks();
    showToast('기본 순서로 초기화했습니다. 저장을 눌러 반영하세요.', 'info', 3000);
  });

  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    switch (el.dataset.action) {
      case 'moveBlock':
        moveBlock(parseInt(el.dataset.index, 10), parseInt(el.dataset.dir, 10));
        break;
    }
  }, { signal });

  document.getElementById('po-blocks').addEventListener('change', (e) => {
    const toggle = e.target.closest('.po-block-enabled');
    if (!toggle) return;
    const idx = parseInt(toggle.dataset.index, 10);
    const block = currentBlockOrder[idx];
    if (!block || REQUIRED_BLOCK_KEYS.has(block.key)) {
      toggle.checked = true;
      return;
    }
    block.enabled = toggle.checked;
    renderBlocks();
  }, { signal });
}

async function loadPromptOrder(profileId, signal) {
  currentProfileId = profileId;
  const blocksEl = document.getElementById('po-blocks');
  const actionsEl = document.getElementById('po-actions');
  if (!blocksEl || !actionsEl) return;

  try {
    const profiles = await apiGet('/chat-profiles', { signal });
    if (signal?.aborted || !blocksEl.isConnected) return;
    const profile = profiles.find(p => p.id === profileId);
    if (!profile) return;

    let savedOrder = [];
    try { savedOrder = JSON.parse(profile.prompt_order_json); } catch { /* 무시 */ }

    if (Array.isArray(savedOrder) && savedOrder.length > 0) {
      currentBlockOrder = savedOrder.map(item => {
        const key = item.kind;
        const base = DEFAULT_PROMPT_BLOCKS.find(b => b.key === key);
        if (!base) return null;
        return {
          ...base,
          enabled: REQUIRED_BLOCK_KEYS.has(key) ? true : item.enabled !== false,
        };
      }).filter(Boolean);
      DEFAULT_PROMPT_BLOCKS.forEach(b => {
        if (!currentBlockOrder.find(o => o.key === b.key)) {
          currentBlockOrder.push({ ...b });
        }
      });
    } else {
      currentBlockOrder = DEFAULT_PROMPT_BLOCKS.map(b => ({ ...b }));
    }

    renderBlocks();
    actionsEl.style.display = 'flex';
  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !blocksEl.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    blocksEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

function renderBlocks() {
  const blocksEl = document.getElementById('po-blocks');
  blocksEl.innerHTML = currentBlockOrder.map((block, i) => {
    const required = REQUIRED_BLOCK_KEYS.has(block.key);
    return `
      <div class="prompt-block-item">
        <span class="block-number">${i + 1}</span>
        <input type="checkbox" class="po-block-enabled">
        <span class="block-label">${escapeHtml(block.label)}</span>
        ${required ? '<span class="badge">필수</span>' : ''}
        <span class="block-key text-secondary">(${escapeHtml(block.key)})</span>
        <div class="block-controls">
          <button type="button" class="btn btn-sm" data-action="moveBlock" aria-label="위로 이동">위로</button>
          <button type="button" class="btn btn-sm" data-action="moveBlock" aria-label="아래로 이동">아래로</button>
        </div>
      </div>
    `;
  }).join('');
  blocksEl.querySelectorAll('.prompt-block-item').forEach((item, index) => {
    const block = currentBlockOrder[index];
    const required = REQUIRED_BLOCK_KEYS.has(block.key);
    const enabled = required ? true : block.enabled !== false;
    item.classList.toggle('disabled-block', !enabled);
    const checkbox = item.querySelector('.po-block-enabled');
    checkbox.dataset.index = String(index);
    checkbox.checked = enabled;
    checkbox.disabled = required;
    checkbox.setAttribute('aria-label', `${block.label} 활성화`);
    const [up, down] = item.querySelectorAll('[data-action="moveBlock"]');
    up.dataset.index = String(index);
    up.dataset.dir = '-1';
    up.disabled = index === 0;
    down.dataset.index = String(index);
    down.dataset.dir = '1';
    down.disabled = index === currentBlockOrder.length - 1;
  });
}

function moveBlock(index, direction) {
  const newIndex = index + direction;
  if (newIndex < 0 || newIndex >= currentBlockOrder.length) return;
  [currentBlockOrder[index], currentBlockOrder[newIndex]] =
    [currentBlockOrder[newIndex], currentBlockOrder[index]];
  renderBlocks();
}

async function savePromptOrder() {
  if (!currentProfileId) return;
  const orderJson = JSON.stringify(currentBlockOrder.map((block, index) => ({
    kind: block.key,
    enabled: REQUIRED_BLOCK_KEYS.has(block.key) ? true : block.enabled !== false,
    order_index: index * 10,
  })));
  try {
    const profiles = await apiGet('/chat-profiles');
    const profile = profiles.find(p => p.id === currentProfileId);
    if (!profile) return;

    await apiPut(`/chat-profiles/${currentProfileId}`, {
      name: profile.name,
      model_profile_id: profile.model_profile_id,
      ai_persona_ids: profile.ai_persona_ids,
      lorebook_ids: profile.lorebook_ids,
      worldbook_ids: profile.worldbook_ids,
      prompt_order_json: orderJson,
      system_base: profile.system_base,
    });
    showToast('프롬프트 순서가 저장되었습니다.', 'success');
  } catch (err) {
    showToast(`저장 실패: ${err.message}`, 'error', 5000);
  }
}
