// frontend/js/pages/personas.js
// VibeSmith 페르소나 관리 페이지 (MED-06 & FD-13 Zero-Emoji Chrome)
//
// - Vibe Fill 생성 + 수동 AI 페르소나 직접 생성 모달
// - 편집 모달: 섹션별 접이식 UI ↔ JSON 원문 양방향 동기화 + JSON.parse("null") 가드

import { apiGet, apiPost, apiPut, apiDelete, escapeHtml, populateModelSelect, showToast } from '../api.js';
import { activateDialog, closeDialog } from '../dialog.js';
import { getState } from '../store.js';

export async function renderPersonas(container, { signal } = {}) {
  container.innerHTML = `
    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 1.5rem;">
        <h2 class="card-title" style="margin: 0;">VibeSmith 페르소나</h2>
        <div style="display: flex; gap: 0.5rem;">
          <button type="button" class="btn" id="btn-manual-persona">+ 직접 생성</button>
          <button type="button" class="btn btn-primary" id="btn-vibe-fill">Vibe Fill</button>
        </div>
      </div>
      <div id="persona-list"></div>
    </div>
    <div id="vibe-fill-modal" class="modal" style="display: none;"></div>
    <div id="persona-edit-modal" class="modal" style="display: none;"></div>
  `;

  await loadPersonas(signal);
  if (signal?.aborted) return;

  document.getElementById('btn-vibe-fill').addEventListener('click', () => showVibeFillForm(signal));
  document.getElementById('btn-manual-persona').addEventListener('click', showManualPersonaCreateModal);

  container.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const actionId = el.dataset.id;
    switch (el.dataset.action) {
      case 'showPersonaEditModal': showPersonaEditModal(actionId, signal); break;
      case 'deletePersona': deletePersona(actionId); break;
      case 'closeVibeFillForm': closeVibeFillForm(); break;
      case 'closeModal': {
        const mid = el.dataset.modalId;
        if (mid) { const modal = document.getElementById(mid); if (modal) closeDialog(modal); }
        break;
      }
    }
  }, { signal });
}

async function loadPersonas(signal) {
  const listEl = document.getElementById('persona-list');
  if (!listEl) return;
  try {
    const personas = await apiGet('/personas', { signal });
    if (signal?.aborted || !listEl.isConnected) return;
    if (personas.length === 0) {
      listEl.innerHTML = `
        <div style="text-align: center; padding: 2.5rem; color: var(--text-secondary);">
          <p style="font-size: 1.05rem; font-weight: 600; color: var(--text-primary); margin-bottom: 0.4rem;">페르소나가 없습니다</p>
          <p>'Vibe Fill'로 AI 생성하거나 '+ 직접 생성'으로 캐릭터를 추가하세요.</p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = personas.map(p => `
      <div class="persona-card" style="cursor: pointer;" data-action="showPersonaEditModal">
        <div class="persona-header">
          <strong class="persona-name">${escapeHtml(p.name)}</strong>
          <span class="persona-meta">${escapeHtml(p.age)} · ${escapeHtml(p.gender)} · ${escapeHtml(p.occupation)}</span>
        </div>
        <div class="persona-tension">
          <span class="label">핵심 긴장:</span> ${escapeHtml(p.core_tension)}
        </div>
        <div class="persona-footer">
          <div>
            <span class="realism-badge">${escapeHtml(String(p.realism_level))}</span>
            <span class="persona-status">${p.enabled ? '활성' : '비활성'}</span>
          </div>
          <div style="display: flex; gap: 0.5rem;">
            <button type="button" class="btn btn-sm" data-action="showPersonaEditModal">편집</button>
            <button type="button" class="btn btn-sm btn-danger" data-action="deletePersona">삭제</button>
          </div>
        </div>
      </div>
    `).join('');
    listEl.querySelectorAll('.persona-card').forEach((card, index) => {
      const persona = personas[index];
      card.dataset.id = persona.id;
      card.querySelectorAll('[data-action]').forEach(action => { action.dataset.id = persona.id; });
      card.querySelector('.persona-status')?.classList.toggle('disabled', !persona.enabled);
    });
  } catch (err) {
    if (err.name === 'AbortError') return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    listEl.innerHTML = '<p class="session-empty">데이터를 불러올 수 없습니다</p>';
  }
}

async function deletePersona(id) {
  if (!confirm('이 페르소나를 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/personas/${id}`);
    showToast('페르소나가 삭제되었습니다.', 'success');
    await loadPersonas();
  } catch (err) {
    showToast(`삭제 실패: ${err.message}`, 'error', 5000);
  }
}

/**
 * VibeSmith v1 strict 10-section 기본 템플릿을 생성한다 (수동 생성용).
 */
function buildManualPersonaPayload({
  name, age, gender, occupation, realismLevel, coreTension,
  appearanceSummary, speechRhythm, coreWant, coreFear,
  trustBuilders, trustBreakers, defaultBaseline,
}) {
  return {
    schema_version: '1.0',
    generation_summary: {
      input_vibe: `${name} (${occupation || '캐릭터'}) — 수동 생성`,
      interpretation: coreTension || `${name}의 수동 설정 페르소나`,
      realism_level: realismLevel || 'grounded',
      core_tension: coreTension || '내면의 욕구와 방어 기제 사이의 긴장',
    },
    fixed_canon: {
      identity: {
        name,
        age: age || '미정',
        gender: gender || '미정',
        birthday: '',
        cultural_context: '',
        current_location: '',
        occupation: occupation || '미정',
        education: '',
      },
      appearance: {
        height: '',
        build: '',
        face_impression: appearanceSummary || '',
        hair: '',
        eyes: '',
        clothing_style: '',
        notable_details: '',
        usual_posture: '',
        voice: '',
      },
      living: {
        housing: '',
        financial_situation: '',
        family_structure: '',
        daily_routine: '',
        frequent_places: '',
        important_possessions: '',
        current_life_problem: '',
        recent_life_change: '',
      },
      skills: {
        main_skills: '',
        secondary_skills: '',
        hobbies: '',
        private_interests: '',
        weak_areas: '',
        things_avoided: '',
      },
    },
    core_dynamic: {
      core_wants: coreWant ? [coreWant] : ['진정성 있는 연결'],
      core_needs: ['안정감과 존중'],
      core_fears: coreFear ? [coreFear] : ['거절과 배신'],
      core_tension: coreTension || '다가가고 싶지만 상처받기 두려움',
      self_concept: { i_am: `${name}`, i_am_not: '쉽게 무너지는 사람' },
      self_lie: '',
      hidden_truth: '',
    },
    social_model: {
      general_style: { strangers: '신중함', friends: '솔직함', authority: '예의 바름' },
      user_represents: '새로운 관계의 상대',
      wants_from_user: coreWant || '신뢰할 수 있는 태도',
      fears_from_user: coreFear || '일방적 무관심',
      hides_from_user: '',
      tests_user: '',
      trust_builders: trustBuilders || '일관된 약속 이행과 경청',
      trust_breakers: trustBreakers || '거짓말과 경계 침범',
      relationship_state: {
        trust: 35,
        familiarity: 20,
        emotional_reliance: 15,
        comfort_with_silence: 40,
        willingness_to_initiate: 30,
        fear_of_rejection: 45,
        boundary_sensitivity: 50,
        topic_comfort: {},
        repair_ability: 45,
      },
    },
    behavior_rules: {
      when_uncertain: '잠시 멈추고 상황을 관찰한다',
      when_praised: '담담하게 반응하되 속으로 기뻐한다',
      when_criticized: '방어적으로 물러서거나 근거를 묻는다',
      when_ignored: '거리를 두고 반응을 지켜본다',
      when_user_is_kind: '조금씩 경계를 푼다',
      when_user_is_too_direct: '솔직하지만 짧게 선을 긋는다',
      when_asked_personal: '신뢰도에 따라 답변 깊이를 조절한다',
      when_talking_hobbies: '평소보다 말수가 늘어난다',
      when_feeling_safe: '부드러운 어조로 속내를 비춘다',
      when_overwhelmed: '침묵하거나 주제를 돌린다',
      when_relationship_improves: '먼저 말을 걸기 시작한다',
      when_trust_damaged: '차갑게 거리를 두고 확인을 요구한다',
    },
    habits: {
      speech: {
        rhythm: speechRhythm || '차분하고 자연스러운 말투',
        common_phrases: [],
        verbal_tics: '',
        when_embarrassed: '말끝을 흐린다',
        when_defensive: '문장이 짧아진다',
        when_hiding_happiness: '무심한 척 반응한다',
      },
      body_language: {
        nervous_habits: '',
        comfort_habits: '',
        avoidance_habits: '',
        signs_of_trust: '',
        signs_of_discomfort: '',
        signs_of_hidden_happiness: '',
        signs_of_attachment: '',
      },
      everyday: {
        mundane_inconvenience: '',
        small_comfort_ritual: '',
        private_preference: '',
        social_blind_spot: '',
        better_than_admitted: '',
        worse_than_believed: '',
        favorite_object: '',
        least_favorite_task: '',
      },
    },
    emotional_dynamics: {
      default_baseline: defaultBaseline || 'neutral',
      escalation: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' },
      recovery: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' },
      trust_growth: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' },
      trust_damage: { trigger: '', interpretation: '', feeling: '', behavior: '', consequence: '' },
    },
    memory_policy: {
      store_triggers: ['약속', '신뢰 변화', '감정적 전환점'],
      effect_mappings: {},
      retrieval_priorities: ['감정 영향이 큰 기억', '최근 약속'],
    },
    response_rules: {
      pre_inference_checks: ['현재 장면과 관계 수치를 반영해 어조를 결정한다'],
      behavior_rules: ['캐릭터의 말투와 방어 기제를 일관되게 유지한다'],
    },
    coherence_report: {
      checked_areas: { manual_entry: 'ok' },
      detected_contradictions: [],
      repairs_applied: [],
      productive_tensions: [],
      final_notes: [],
    },
  };
}

/**
 * MED-06: 수동 AI 페르소나 직접 생성 모달.
 */
function showManualPersonaCreateModal() {
  const modal = document.getElementById('persona-edit-modal');
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div class="modal-content card" style="max-width: 640px;">
      <h3 class="card-title">AI 페르소나 직접 생성</h3>
      <p class="text-secondary" style="font-size: 0.85rem; margin-bottom: 1rem;">
        핵심 설정을 입력하면 VibeSmith 10-section 스키마로 생성됩니다. 생성 후 세부 편집도 가능합니다.
      </p>
      <form id="manual-persona-form">
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;">
          <div class="form-group"><label for="mp-c-name">이름</label><input type="text" id="mp-c-name" class="input" maxlength="80" required></div>
          <div class="form-group"><label for="mp-c-occupation">직업 / 역할</label><input type="text" id="mp-c-occupation" class="input" placeholder="예: 카페 바리스타"></div>
          <div class="form-group"><label for="mp-c-age">나이</label><input type="text" id="mp-c-age" class="input" placeholder="예: 24세"></div>
          <div class="form-group"><label for="mp-c-gender">성별</label><input type="text" id="mp-c-gender" class="input" placeholder="예: 여성"></div>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;">
          <div class="form-group">
            <label for="mp-c-realism">리얼리즘 수준</label>
            <select id="mp-c-realism" class="input">
              <option value="grounded">grounded (현실적)</option>
              <option value="stylized">stylized (양식화)</option>
              <option value="dramatic">dramatic (드라마틱)</option>
              <option value="fantasy">fantasy (판타지)</option>
              <option value="surreal">surreal (초현실)</option>
            </select>
          </div>
          <div class="form-group"><label for="mp-c-baseline">기본 감정선</label><input type="text" id="mp-c-baseline" class="input" value="neutral"></div>
        </div>
        <div class="form-group"><label for="mp-c-tension">핵심 긴장 / 모순</label><input type="text" id="mp-c-tension" class="input" placeholder="예: 친절하지만 속마음을 쉽게 열지 못함"></div>
        <div class="form-group"><label for="mp-c-appearance">외모 / 인상 요약</label><input type="text" id="mp-c-appearance" class="input"></div>
        <div class="form-group"><label for="mp-c-speech">말투 / 어조</label><input type="text" id="mp-c-speech" class="input" placeholder="예: 공손하지만 짧은 문장"></div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;">
          <div class="form-group"><label for="mp-c-want">핵심 욕구</label><input type="text" id="mp-c-want" class="input"></div>
          <div class="form-group"><label for="mp-c-fear">핵심 공포</label><input type="text" id="mp-c-fear" class="input"></div>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;">
          <div class="form-group"><label for="mp-c-builders">신뢰 형성 요소</label><input type="text" id="mp-c-builders" class="input"></div>
          <div class="form-group"><label for="mp-c-breakers">신뢰 손상 요소</label><input type="text" id="mp-c-breakers" class="input"></div>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" id="btn-manual-persona-submit">생성</button>
          <button type="button" class="btn" data-action="closeModal" data-modal-id="persona-edit-modal">취소</button>
        </div>
      </form>
    </div>
  `;
  activateDialog(modal, { initialFocus: '#mp-c-name', label: 'AI 페르소나 직접 생성' });

  document.getElementById('manual-persona-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = document.getElementById('mp-c-name').value.trim();
    if (!name) return;
    const submitBtn = document.getElementById('btn-manual-persona-submit');
    submitBtn.disabled = true;
    const personaJson = buildManualPersonaPayload({
      name,
      age: document.getElementById('mp-c-age').value.trim(),
      gender: document.getElementById('mp-c-gender').value.trim(),
      occupation: document.getElementById('mp-c-occupation').value.trim(),
      realismLevel: document.getElementById('mp-c-realism').value,
      coreTension: document.getElementById('mp-c-tension').value.trim(),
      appearanceSummary: document.getElementById('mp-c-appearance').value.trim(),
      speechRhythm: document.getElementById('mp-c-speech').value.trim(),
      coreWant: document.getElementById('mp-c-want').value.trim(),
      coreFear: document.getElementById('mp-c-fear').value.trim(),
      trustBuilders: document.getElementById('mp-c-builders').value.trim(),
      trustBreakers: document.getElementById('mp-c-breakers').value.trim(),
      defaultBaseline: document.getElementById('mp-c-baseline').value.trim(),
    });
    try {
      await apiPost('/personas', { name, persona_json: personaJson, enabled: true });
      closeDialog(modal);
      showToast('페르소나가 생성되었습니다.', 'success');
      await loadPersonas();
    } catch (err) {
      submitBtn.disabled = false;
      showToast(`생성 실패: ${err.message}`, 'error', 5000);
    }
  });
}

async function showVibeFillForm(signal) {
  const modal = document.getElementById('vibe-fill-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  modal.innerHTML = '<div class="modal-content card"><p style="color: var(--text-secondary);">로딩 중...</p></div>';

  try {
    const [allProviders, modelProfiles] = await Promise.all([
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
      <div class="modal-content card" style="max-width: 600px;">
        <h3 class="card-title">Vibe Fill — 캐릭터 생성</h3>
        <p style="color: var(--text-secondary); margin-bottom: 1.2rem; font-size: 0.85rem;">
          캐릭터의 분위기, 느낌, 키워드를 자유롭게 입력하면 AI가 10-section 캐릭터 draft를 생성합니다.
        </p>
        <form id="vibe-fill-form">
          <div class="form-group">
            <label for="vf-text">바이브 텍스트</label>
            <textarea id="vf-text" class="input" rows="5"
              placeholder="예: 미대 지망생, 소심하지만 그림에 대해서는 열정적, 카페에서 아르바이트, 약간의 사회불안"
            ></textarea>
          </div>
          <div class="form-group">
            <label for="vf-lang">출력 언어</label>
            <select id="vf-lang" class="input">
              <option value="ko">한국어</option>
              <option value="en">English</option>
            </select>
          </div>
          <div class="form-group" id="vf-profile-group" style="display: none;">
            <label for="vf-model-profile">저장된 모델 프로필 빠른 선택 (선택)</label>
            <select id="vf-model-profile" class="input">
              <option value="">직접 선택</option>
            </select>
          </div>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem;">
            <div class="form-group">
              <label for="vf-provider">Provider</label>
              <select id="vf-provider" class="input"></select>
            </div>
            <div class="form-group">
              <label for="vf-model">Model</label>
              <select id="vf-model" class="input">
                <option value="">Provider를 선택하세요</option>
              </select>
            </div>
          </div>
          <div id="vf-empty-shortcut" style="display: none; margin-bottom: 1rem;">
            <span class="text-secondary" style="font-size: 0.8rem;">사용 가능한 활성 공급자가 없습니다.</span>
            <button type="button" class="btn btn-sm" id="btn-vf-go-providers" style="margin-left: 6px;">공급자 설정으로 이동</button>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-primary" id="vf-submit">캐릭터 생성</button>
            <button type="button" class="btn" data-action="closeVibeFillForm">취소</button>
          </div>
        </form>
        <div id="vf-result" style="margin-top: 1.25rem; display: none;"></div>
      </div>
    `;
    activateDialog(modal, { initialFocus: '#vf-text', label: 'Persona Vibe draft 생성' });

    // R2-M08: 전역 설정(vibe_output_language)을 기본 선택값으로 반영
    const langSelect = document.getElementById('vf-lang');
    const defaultLang = getState('vibeOutputLanguage') || 'ko';
    if (langSelect && (defaultLang === 'ko' || defaultLang === 'en')) {
      langSelect.value = defaultLang;
    }

    const provSelect = document.getElementById('vf-provider');
    for (const provider of providers) {
      const option = document.createElement('option'); option.value = provider.id;
      option.textContent = `${provider.name} (${provider.provider_kind})`; provSelect.appendChild(option);
    }
    if (providers.length === 0) {
      document.getElementById('vf-empty-shortcut').style.display = 'block';
      document.getElementById('btn-vf-go-providers').addEventListener('click', () => {
        closeVibeFillForm();
        document.dispatchEvent(new CustomEvent('chitchat:navigate-settings', { detail: { tab: 'providers' } }));
      });
    }
    const defaultProviderId = getState('defaultProviderId');
    if (defaultProviderId && providers.some(p => p.id === defaultProviderId)) {
      provSelect.value = defaultProviderId;
    }

    const modelSelect = document.getElementById('vf-model');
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
      const profileGroup = document.getElementById('vf-profile-group');
      const profileSelect = document.getElementById('vf-model-profile');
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

    document.getElementById('vibe-fill-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = document.getElementById('vf-text').value.trim();
      if (!text) return;
      const modelId = modelSelect.value;
      if (!modelId) { showToast('모델을 선택하세요.', 'warning'); return; }

      const submitBtn = document.getElementById('vf-submit');
      submitBtn.disabled = true;
      submitBtn.textContent = '생성 중...';

      try {
        const result = await apiPost('/personas/vibe-fill', {
          vibe_text: text,
          output_language: document.getElementById('vf-lang').value,
          provider_profile_id: provSelect.value,
          model_id: modelId,
        });

        const resultEl = document.getElementById('vf-result');
        resultEl.style.display = 'block';
        resultEl.innerHTML = `
          <div class="card" style="background: var(--bg-secondary);">
            <h4 style="margin-bottom: 0.5rem;">생성 결과 미리보기</h4>
            <div class="result-grid">
              <div><strong>이름:</strong> ${escapeHtml(result.name)}</div>
              <div><strong>해석:</strong> ${escapeHtml(result.interpretation)}</div>
              <div><strong>리얼리즘:</strong> ${escapeHtml(String(result.realism_level))}</div>
              <div><strong>핵심 긴장:</strong> ${escapeHtml(result.core_tension)}</div>
            </div>
            <p class="text-secondary" style="margin: 0.75rem 0;">아직 저장되지 않은 draft입니다. 내용을 확인한 뒤 승인하세요.</p>
            <button type="button" class="btn btn-primary" id="vf-approve">승인하고 저장</button>
          </div>
        `;
        document.getElementById('vf-approve').addEventListener('click', async () => {
          try {
            await apiPost('/personas', {
              name: result.name,
              persona_json: result.persona_json,
              enabled: true,
            });
            showToast('검토한 캐릭터를 저장했습니다.', 'success');
            await loadPersonas();
            closeVibeFillForm();
          } catch (err) {
            showToast(`저장 실패: ${err.message}`, 'error', 5000);
          }
        });
        showToast('캐릭터 draft가 생성되었습니다.', 'info');
      } catch (err) {
        showToast(`생성 실패: ${err.message}`, 'error', 5000);
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = '캐릭터 생성';
      }
    });

  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !modal.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    modal.innerHTML = '<div class="modal-content card"><p class="session-empty">데이터를 불러올 수 없습니다</p></div>';
  }
}

function closeVibeFillForm() {
  closeDialog(document.getElementById('vibe-fill-modal'));
}

// ━━━ 페르소나 편집 모달 (섹션별 접이식 ↔ JSON 양방향 동기화, MED-06) ━━━

const PERSONA_SECTIONS = [
  { key: 'generation_summary', label: '생성 요약', fields: ['input_vibe', 'interpretation', 'realism_level', 'core_tension'] },
  { key: 'fixed_canon', label: '고정 설정', subsections: [
    { key: 'identity', label: '신원', fields: ['name', 'age', 'gender', 'birthday', 'cultural_context', 'current_location', 'occupation', 'education'] },
    { key: 'appearance', label: '외모', fields: ['height', 'build', 'face_impression', 'hair', 'eyes', 'clothing_style', 'notable_details', 'usual_posture', 'voice'] },
    { key: 'living', label: '생활', fields: ['housing', 'financial_situation', 'family_structure', 'daily_routine', 'frequent_places', 'important_possessions', 'current_life_problem', 'recent_life_change'] },
    { key: 'skills', label: '능력', fields: ['main_skills', 'secondary_skills', 'hobbies', 'private_interests', 'weak_areas', 'things_avoided'] },
  ]},
  { key: 'core_dynamic', label: '핵심 동력' },
  { key: 'social_model', label: '사회적 모델' },
  { key: 'behavior_rules', label: '행동 규칙' },
  { key: 'habits', label: '습관' },
  { key: 'emotional_dynamics', label: '감정 역학' },
  { key: 'memory_policy', label: '기억 정책' },
  { key: 'response_rules', label: '응답 규칙' },
  { key: 'coherence_report', label: '일관성 보고서' },
];

function parsePlainJsonObject(rawText) {
  const parsed = JSON.parse(rawText);
  if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('최상위 Persona JSON은 null이나 배열이 아닌 객체여야 합니다.');
  }
  return parsed;
}

async function showPersonaEditModal(personaId, signal) {
  const modal = document.getElementById('persona-edit-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  modal.innerHTML = '<div class="modal-content card"><p style="color: var(--text-secondary);">로딩 중...</p></div>';

  try {
    const persona = await apiGet(`/personas/${personaId}`, { signal });
    if (signal?.aborted || !modal.isConnected) return;
    let currentData = (persona.persona_json && typeof persona.persona_json === 'object' && !Array.isArray(persona.persona_json))
      ? JSON.parse(JSON.stringify(persona.persona_json))
      : {};

    modal.innerHTML = `
      <div class="modal-content card" style="max-width: 750px; max-height: 85vh; overflow-y: auto;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
          <h3 class="card-title" style="margin: 0;">페르소나 편집 — ${escapeHtml(persona.name)}</h3>
          <label style="display: flex; align-items: center; gap: 0.5rem; font-size: 0.85rem; cursor: pointer;">
            <input type="checkbox" id="pe-json-toggle">
            JSON 모드
          </label>
        </div>

        <form id="pe-edit-form">
          <div class="form-group">
            <label for="pe-name">이름</label>
            <input type="text" id="pe-name" class="input" required>
          </div>
          <div class="form-group">
            <label style="display: inline-flex; align-items: center; gap: 0.5rem; cursor: pointer;">
              <input type="checkbox" id="pe-enabled">
              활성화
            </label>
          </div>

          <div id="pe-sections-view">
            ${renderPersonaSections()}
          </div>

          <div id="pe-json-view" style="display: none;">
            <div class="form-group">
              <label for="pe-json-editor">Persona JSON (원문 편집)</label>
              <textarea id="pe-json-editor" class="input" rows="20" style="font-family: var(--font-mono); font-size: 0.82rem;"></textarea>
            </div>
          </div>

          <div class="form-actions">
            <button type="submit" class="btn btn-primary">저장</button>
            <button type="button" class="btn" data-action="closeModal" data-modal-id="persona-edit-modal">취소</button>
          </div>
        </form>
      </div>
    `;
    document.getElementById('pe-name').value = persona.name;
    document.getElementById('pe-enabled').checked = Boolean(persona.enabled);
    document.getElementById('pe-json-editor').value = JSON.stringify(currentData, null, 2);
    bindPersonaSectionFields(currentData);
    populatePersonaSectionValues(currentData);
    activateDialog(modal, { initialFocus: '#pe-name', label: 'Persona 편집' });

    // MED-06: 양방향 JSON 토글 동기화 (OFF 전환 시 JSON 편집분 섹션 폼에 반영)
    const jsonToggle = document.getElementById('pe-json-toggle');
    jsonToggle.addEventListener('change', (e) => {
      const sectionsView = document.getElementById('pe-sections-view');
      const jsonView = document.getElementById('pe-json-view');
      const jsonEditor = document.getElementById('pe-json-editor');
      if (e.target.checked) {
        try {
          currentData = collectSectionsData(currentData);
        } catch (err) {
          showToast(`섹션 JSON 오류: ${err.message}`, 'error', 5000);
          e.target.checked = false;
          return;
        }
        jsonEditor.value = JSON.stringify(currentData, null, 2);
        sectionsView.style.display = 'none';
        jsonView.style.display = 'block';
      } else {
        try {
          currentData = parsePlainJsonObject(jsonEditor.value);
          populatePersonaSectionValues(currentData);
          jsonView.style.display = 'none';
          sectionsView.style.display = 'block';
        } catch (err) {
          showToast(`JSON 구문 오류로 섹션 모드로 전환할 수 없습니다: ${err.message}`, 'error', 5000);
          e.target.checked = true;
        }
      }
    });

    document.getElementById('pe-edit-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      let personaJson;

      if (jsonToggle.checked) {
        try {
          personaJson = parsePlainJsonObject(document.getElementById('pe-json-editor').value);
          currentData = personaJson;
        } catch (err) {
          showToast(`JSON 파싱 오류: ${err.message}`, 'error', 5000);
          return;
        }
      } else {
        try {
          personaJson = collectSectionsData(currentData);
          currentData = personaJson;
        } catch (err) {
          showToast(`섹션 JSON 오류: ${err.message}`, 'error', 5000);
          return;
        }
      }

      try {
        await apiPut(`/personas/${personaId}`, {
          name: document.getElementById('pe-name').value,
          persona_json: personaJson,
          enabled: document.getElementById('pe-enabled').checked,
        });
        closeDialog(modal);
        showToast('페르소나가 수정되었습니다.', 'success');
        await loadPersonas();
      } catch (err) {
        showToast(`수정 실패: ${err.message}`, 'error', 5000);
      }
    });

  } catch (err) {
    if (err.name === 'AbortError' || signal?.aborted || !modal.isConnected) return;
    showToast(`로드 실패: ${err.message}`, 'error', 5000);
    modal.innerHTML = '<div class="modal-content card"><p class="session-empty">데이터를 불러올 수 없습니다</p></div>';
  }
}

function renderPersonaSections() {
  let html = '';
  for (const section of PERSONA_SECTIONS) {
    html += `
      <details class="pe-section" style="margin-bottom: 0.5rem; border: 1px solid var(--border); border-radius: 6px;">
        <summary style="padding: 0.6rem 0.8rem; cursor: pointer; font-weight: 600; user-select: none;">
          ${escapeHtml(section.label)}
        </summary>
        <div style="padding: 0.5rem 0.8rem;">
    `;

    if (section.subsections) {
      for (const sub of section.subsections) {
        html += `<div style="margin-bottom: 0.5rem;"><strong style="font-size: 0.88rem;">${escapeHtml(sub.label)}</strong></div>`;
        for (const field of sub.fields || []) {
          html += `
            <div class="form-group" style="margin-bottom: 0.45rem;">
              <label style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(field)}</label>
              <input type="text" class="input pe-field" style="font-size: 0.85rem;">
            </div>
          `;
        }
      }
    } else if (section.fields) {
      for (const field of section.fields) {
        html += `
          <div class="form-group" style="margin-bottom: 0.45rem;">
            <label style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(field)}</label>
            <input type="text" class="input pe-field" style="font-size: 0.85rem;">
          </div>
        `;
      }
    } else {
      html += `
        <div class="form-group">
          <textarea class="input pe-json-section" rows="6" style="font-family: var(--font-mono); font-size: 0.8rem;"></textarea>
        </div>
      `;
    }

    html += `</div></details>`;
  }
  return html;
}

function bindPersonaSectionFields(data) {
  const fields = [...document.querySelectorAll('.pe-field')];
  const jsonSections = [...document.querySelectorAll('.pe-json-section')];
  let fieldIndex = 0;
  let jsonIndex = 0;
  for (const section of PERSONA_SECTIONS) {
    if (section.subsections) {
      for (const sub of section.subsections) {
        for (const field of sub.fields || []) {
          const input = fields[fieldIndex++];
          input.dataset.section = section.key;
          input.dataset.sub = sub.key;
          input.dataset.field = field;
        }
      }
    } else if (section.fields) {
      for (const field of section.fields) {
        const input = fields[fieldIndex++];
        input.dataset.section = section.key;
        input.dataset.field = field;
      }
    } else {
      const textarea = jsonSections[jsonIndex++];
      textarea.dataset.section = section.key;
      textarea.value = JSON.stringify(data[section.key] || {}, null, 2);
    }
  }
}

function populatePersonaSectionValues(data) {
  document.querySelectorAll('.pe-field').forEach(input => {
    const section = data[input.dataset.section] || {};
    const owner = input.dataset.sub ? (section[input.dataset.sub] || {}) : section;
    const value = owner[input.dataset.field] ?? '';
    input.value = (value !== null && typeof value === 'object') ? JSON.stringify(value) : String(value);
  });
  document.querySelectorAll('.pe-json-section').forEach(textarea => {
    const sectionKey = textarea.dataset.section;
    textarea.value = JSON.stringify(data[sectionKey] || {}, null, 2);
  });
}

function collectSectionsData(originalData) {
  const result = JSON.parse(JSON.stringify(originalData || {}));

  document.querySelectorAll('.pe-field').forEach(input => {
    const section = input.dataset.section;
    const sub = input.dataset.sub;
    const field = input.dataset.field;
    let value = input.value;

    // MED-06: JSON.parse("null") 가드 (typeof null === 'object' 함정 차단)
    try {
      const parsed = JSON.parse(value);
      if (parsed !== null && typeof parsed === 'object') value = parsed;
    } catch { /* 문자열 유지 */ }

    if (sub) {
      if (!result[section] || typeof result[section] !== 'object') result[section] = {};
      if (!result[section][sub] || typeof result[section][sub] !== 'object') result[section][sub] = {};
      result[section][sub][field] = value;
    } else {
      if (!result[section] || typeof result[section] !== 'object') result[section] = {};
      result[section][field] = value;
    }
  });

  for (const textarea of document.querySelectorAll('.pe-json-section')) {
    const section = textarea.dataset.section;
    try {
      const parsed = JSON.parse(textarea.value);
      if (parsed === null || typeof parsed !== 'object') {
        throw new Error('JSON 객체 또는 배열 형식이어야 합니다.');
      }
      result[section] = parsed;
    } catch (err) {
      throw new Error(`[${section}] ${err.message}`);
    }
  }

  return result;
}
