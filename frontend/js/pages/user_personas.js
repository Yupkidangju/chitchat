import { apiDelete, apiGet, apiPost, apiPut, showToast } from '../api.js';

export async function renderUserPersonas(container, { signal } = {}) {
  const personas = await apiGet('/user-personas', { signal });
  if (signal?.aborted) return;
  container.innerHTML = `
    <div class="card">
      <h2 class="card-title">사용자 역할과 경계</h2>
      <p class="text-secondary">RP에서 내가 누구인지, 말투와 넘지 말아야 할 경계를 직접 관리합니다.</p>
      <form id="up-form">
        <input type="hidden" id="up-id">
        <div class="form-group"><label for="up-name">이름</label><input id="up-name" class="input" maxlength="80" required></div>
        <div class="form-group"><label for="up-description">역할 설명</label><textarea id="up-description" class="input" rows="3"></textarea></div>
        <div class="form-group"><label for="up-style">말투</label><input id="up-style" class="input"></div>
        <div class="form-group"><label for="up-boundaries">경계</label><textarea id="up-boundaries" class="input" rows="3"></textarea></div>
        <div class="form-group">
          <label style="display: inline-flex; align-items: center; gap: 0.5rem; cursor: pointer;">
            <input type="checkbox" id="up-enabled" checked>
            활성화 (프롬프트 주입 포함)
          </label>
        </div>
        <div class="form-actions"><button class="btn btn-primary" type="submit">저장</button><button class="btn" type="reset" id="btn-up-reset">새로 작성</button></div>
      </form>
    </div>
    <div class="card"><h3>저장된 사용자 역할</h3><div id="up-list"></div></div>`;

  const list = document.getElementById('up-list');
  list.replaceChildren(...personas.map(persona => {
    const row = document.createElement('div');
    row.className = 'list-row';
    const text = document.createElement('span');
    const statusTag = persona.enabled === false ? ' [비활성]' : '';
    text.textContent = `${persona.name}${statusTag} — ${persona.description}`;
    const edit = document.createElement('button');
    edit.type = 'button'; edit.className = 'btn btn-sm'; edit.textContent = '편집';
    edit.addEventListener('click', () => {
      document.getElementById('up-id').value = persona.id;
      document.getElementById('up-name').value = persona.name;
      document.getElementById('up-description').value = persona.description;
      document.getElementById('up-style').value = persona.speaking_style;
      document.getElementById('up-boundaries').value = persona.boundaries;
      document.getElementById('up-enabled').checked = persona.enabled !== false;
      document.getElementById('up-name').focus();
    });
    const remove = document.createElement('button');
    remove.type = 'button'; remove.className = 'btn btn-sm btn-danger'; remove.textContent = '삭제';
    remove.addEventListener('click', async () => {
      try {
        await apiDelete(`/user-personas/${persona.id}`);
        if (signal?.aborted) return;
        await renderUserPersonas(container, { signal });
      }
      catch (error) {
        if (signal?.aborted || error.name === 'AbortError') return;
        showToast(`삭제 실패: ${error.message}`, 'error', 5000);
      }
    });
    row.append(text, edit, remove);
    return row;
  }));

  const form = document.getElementById('up-form');
  // Invariant (FD-07/CRIT-08): type="reset" does not clear hidden #up-id in HTML forms;
  // explicitly clear it so creating a new UserPersona never overwrites an edited one.
  form.addEventListener('reset', () => {
    const idInput = document.getElementById('up-id');
    const enabledInput = document.getElementById('up-enabled');
    if (idInput) {
      idInput.defaultValue = '';
      idInput.value = '';
      queueMicrotask(() => {
        if (idInput.isConnected) idInput.value = '';
        if (enabledInput?.isConnected) enabledInput.checked = true;
      });
    }
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const id = document.getElementById('up-id').value;
    const payload = {
      name: document.getElementById('up-name').value.trim(),
      description: document.getElementById('up-description').value.trim(),
      speaking_style: document.getElementById('up-style').value.trim(),
      boundaries: document.getElementById('up-boundaries').value.trim(),
      enabled: Boolean(document.getElementById('up-enabled')?.checked ?? true),
    };
    try {
      if (id) await apiPut(`/user-personas/${id}`, payload);
      else await apiPost('/user-personas', payload);
      if (signal?.aborted) return;
      await renderUserPersonas(container, { signal });
    } catch (error) {
      if (signal?.aborted || error.name === 'AbortError') return;
      showToast(`저장 실패: ${error.message}`, 'error', 5000);
    }
  });
}
