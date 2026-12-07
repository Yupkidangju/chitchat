// frontend/js/pages/settings.js
// 일반 설정 페이지 (FD-13 Monochrome Light/Dark + --font-size-base + defaultProviderId + streaming_enabled)

import { apiGet, apiPost, apiPut, showToast } from '../api.js';
import { setState } from '../store.js';

export async function renderSettings(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <h2 class="card-title">일반 설정</h2>
      <div id="settings-content">
        <p style="color: var(--text-secondary);">설정 로딩 중...</p>
      </div>
    </div>
  `;

  let settings = {};
  let providers = [];
  try {
    [settings, providers] = await Promise.all([
      apiGet('/settings', { signal }),
      apiGet('/providers', { signal }),
    ]);
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`설정 로드 실패: ${err.message}`, 'error', 5000);
    document.getElementById('settings-content').innerHTML =
      '<p class="session-empty">설정을 불러올 수 없습니다</p>';
    return;
  }
  if (signal?.aborted) return;

  const contentEl = document.getElementById('settings-content');
  contentEl.innerHTML = `
    <div class="settings-section">
      <h3 class="settings-section-title">표시 설정</h3>
      <div class="form-group">
        <label for="set-theme">테마</label>
        <select id="set-theme" class="input">
          <option value="light">Monochrome Light (기본)</option>
          <option value="dark">Monochrome Dark</option>
        </select>
      </div>
      <div class="form-group">
        <label for="set-font-size">폰트 크기</label>
        <select id="set-font-size" class="input">
          <option value="small">작게 (13px)</option>
          <option value="medium">보통 (15px)</option>
          <option value="large">크게 (17px)</option>
        </select>
      </div>
      <div class="form-group">
        <label for="set-vibe-lang">Vibe Fill 출력 언어</label>
        <select id="set-vibe-lang" class="input">
          <option value="ko">한국어</option>
          <option value="en">English</option>
        </select>
      </div>
    </div>

    <div class="settings-section" style="margin-top: 1.5rem;">
      <h3 class="settings-section-title">채팅 및 기본값</h3>
      <div class="form-group">
        <label for="set-streaming">스트리밍 채팅</label>
        <select id="set-streaming" class="input">
          <option value="true">활성화 (실시간 청크 스트리밍)</option>
          <option value="false">비활성화 (완료 후 일괄 응답)</option>
        </select>
      </div>
      <div class="form-group">
        <label for="set-default-provider">기본 Provider</label>
        <select id="set-default-provider" class="input">
          <option value="">선택 안 함</option>
        </select>
        <small class="text-muted" style="font-size: 0.75rem; display: block; margin-top: 4px;">
          모델 설정 및 Vibe Fill 모달에서 기본 선택되는 공급자입니다.
        </small>
      </div>
    </div>

    <div style="margin-top: 1.5rem; display: flex; gap: 0.5rem; align-items: center;">
      <button type="button" class="btn btn-primary" id="btn-save-settings">저장</button>
      <span id="settings-status" style="color: var(--success); font-size: 0.85rem;"></span>
    </div>

    <div class="settings-section" style="margin-top: 2rem; padding-top: 1.5rem; border-top: 1px solid var(--border);">
      <h3 class="settings-section-title">데이터 관리</h3>
      <div class="form-group">
        <label for="settings-app-data-dir">앱 데이터 경로</label>
        <input type="text" id="settings-app-data-dir" class="input" readonly
          style="background: var(--bg-secondary); cursor: default; font-family: var(--font-mono); font-size: 0.8rem;">
      </div>
      <div style="margin-top: 0.75rem;">
        <button type="button" class="btn btn-danger" id="btn-reset-settings">설정 초기화</button>
        <small class="text-muted" style="font-size: 0.75rem; display: block; margin-top: 4px;">
          모든 설정을 기본값으로 되돌립니다. 프로필과 세션 데이터는 유지됩니다.
        </small>
      </div>
    </div>
  `;

  document.getElementById('set-theme').value = settings.theme === 'dark' ? 'dark' : 'light';
  document.getElementById('set-font-size').value = settings.font_size || 'medium';
  document.getElementById('set-vibe-lang').value = settings.vibe_output_language || 'ko';
  document.getElementById('set-streaming').value = settings.streaming_enabled === false ? 'false' : 'true';

  const providerSelect = document.getElementById('set-default-provider');
  for (const provider of providers) {
    const option = document.createElement('option');
    option.value = provider.id;
    option.textContent = `${provider.name} (${provider.provider_kind})`;
    providerSelect.appendChild(option);
  }
  providerSelect.value = settings.default_provider_id || '';
  document.getElementById('settings-app-data-dir').value = settings.app_data_dir || '';

  // Durable mutation: signal 미전달 (탭 전환 후에도 서버 커밋 보장)
  document.getElementById('btn-save-settings').addEventListener('click', async () => {
    const theme = document.getElementById('set-theme').value;
    const fontSize = document.getElementById('set-font-size').value;
    const defaultProviderId = document.getElementById('set-default-provider').value;
    const vibeLang = document.getElementById('set-vibe-lang').value || 'ko';
    try {
      await apiPut('/settings', {
        vibe_output_language: vibeLang,
        theme,
        font_size: fontSize,
        streaming_enabled: document.getElementById('set-streaming').value === 'true',
        default_provider_id: defaultProviderId,
      });
      setState('defaultProviderId', defaultProviderId);
      setState('vibeOutputLanguage', vibeLang);
      applyFontSize(fontSize);
      applyTheme(theme);
      if (signal?.aborted) return;

      const statusEl = document.getElementById('settings-status');
      if (statusEl) {
        statusEl.textContent = '저장 완료';
        setTimeout(() => {
          if (statusEl.isConnected) statusEl.textContent = '';
        }, 2000);
      }
    } catch (err) {
      if (signal?.aborted || err.name === 'AbortError') return;
      showToast(`저장 실패: ${err.message}`, 'error', 5000);
    }
  });

  document.getElementById('btn-reset-settings').addEventListener('click', async () => {
    if (!confirm('모든 설정을 기본값으로 초기화하시겠습니까?')) return;
    try {
      await apiPost('/settings/reset', {});
      setState('defaultProviderId', '');
      setState('vibeOutputLanguage', 'ko');
      applyFontSize('medium');
      applyTheme('light');
      if (signal?.aborted) return;
      await renderSettings(container, { signal });
    } catch (err) {
      if (signal?.aborted || err.name === 'AbortError') return;
      showToast(`초기화 실패: ${err.message}`, 'error', 5000);
    }
  });
}

/**
 * 폰트 크기를 CSS 변수 --font-size-base에 즉시 적용한다 (designs.md §21.3: 13px/15px/17px).
 */
export function applyFontSize(size) {
  const sizeMap = { small: '13px', medium: '15px', large: '17px' };
  const resolved = sizeMap[size] || '15px';
  document.documentElement.style.setProperty('--font-size-base', resolved);
  setState('fontSize', sizeMap[size] ? size : 'medium');
}

/**
 * Monochrome Editorial B&W 이중 테마를 즉시 적용한다 (기본: light).
 */
export function applyTheme(theme) {
  const normalized = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.dataset.theme = normalized;
  setState('theme', normalized);
}
