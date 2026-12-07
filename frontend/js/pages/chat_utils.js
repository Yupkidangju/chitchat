// frontend/js/pages/chat_utils.js
// [v1.1.1] 채팅 공용 유틸리티 — 순환 import 방지용 분리 모듈
//
// chat_session.js와 chat_composer.js 모두에서 사용하는 공용 함수를
// 이 모듈에 분리하여 순환 의존성(Circular Dependency)을 방지한다.

import { escapeHtml } from '../api.js';
import { getState } from '../store.js';

export const MAX_RENDERED_MESSAGES = 500;

// Invariant (FD-07/CRIT-08): 세션 전환 및 페이지 이탈 시 이전 세션의 비동기 요청과
// WebSocket 핸드셰이크를 즉시 무효화해 크로스-세션 오염과 WS limit=2 누수를 방지한다.
let sessionGeneration = 0;
let sessionAbortController = null;
export const renderedMessageIds = new Set();

export function registerRenderedMessageId(messageId) {
  if (messageId) renderedMessageIds.add(messageId);
}

export function getSessionGeneration() {
  return sessionGeneration;
}

export function getSessionSignal() {
  return sessionAbortController?.signal;
}

export function beginSessionScope() {
  sessionGeneration += 1;
  sessionAbortController?.abort();
  sessionAbortController = new AbortController();
  return { generation: sessionGeneration, signal: sessionAbortController.signal };
}

export function invalidateSessionScope() {
  sessionGeneration += 1;
  sessionAbortController?.abort();
  sessionAbortController = null;
  return sessionGeneration;
}

export function isCurrentSession(sessionId, generation) {
  return Boolean(sessionId)
    && generation === sessionGeneration
    && getState('currentSessionId') === sessionId;
}

/**
 * 상위 세션 AbortSignal과 연동되는 개별 요청용 AbortController를 생성한다.
 */
export function createLinkedAbortController(parentSignal) {
  const controller = new AbortController();
  if (!parentSignal) return { controller, cleanup: () => {} };
  if (parentSignal.aborted) {
    controller.abort(parentSignal.reason);
    return { controller, cleanup: () => {} };
  }
  const onAbort = () => controller.abort(parentSignal.reason);
  parentSignal.addEventListener('abort', onAbort, { once: true });
  return {
    controller,
    cleanup: () => parentSignal.removeEventListener('abort', onAbort),
  };
}

export function enforceMessageDomLimit(container) {
  while (container.querySelectorAll('.message').length > MAX_RENDERED_MESSAGES) {
    container.querySelector('.message')?.remove();
  }
}

export function formatTurnResultStatus(status) {
  const key = String(status || '');
  switch (key) {
    case 'applied':
      return { text: '상태 적용됨', modifier: 'applied' };
    case 'partial':
      return { text: '부분 상태 적용됨', modifier: 'partial' };
    case 'failed':
      return { text: '상태 분석 실패 · 응답 보존됨', modifier: 'failed' };
    case 'skipped':
      return { text: '상태 분석 생략', modifier: 'no_change' };
    case 'no_change':
      return { text: '상태 변화 없음', modifier: 'no_change' };
    default:
      return null;
  }
}

/**
 * [v1.0.0] 메시지 버블 HTML을 생성한다.
 * assistant 메시지에는 프롬프트 보기, 턴 결과, 재로드 시 보존되는 턴 상태 배지를 포함한다.
 * [v1.1.1] data-prompt-msg-id 이벤트 위임 방식
 */
export function renderMessageBubble(m) {
  const roleLabel = m.role === 'user' ? '나' : 'AI';
  let buttons = '';
  if (m.role === 'assistant') {
    buttons += '<button type="button" class="btn-show-prompt">프롬프트</button>';
    buttons += '<button type="button" class="btn-show-turn-result">턴 분석</button>';
    if (m.turn_result_status === 'failed' || m.turn_result_status === 'partial') {
      buttons += '<button type="button" class="btn-retry-analysis">재분석</button>';
    }
  }
  buttons += '<button type="button" class="btn-rewind">되감기</button>';
  if (m.role === 'assistant' && m.turn_result_status) {
    buttons += '<span class="turn-status"></span>';
  }
  const truncatedNote = m.content_truncated
    ? `<div class="text-secondary" role="status">내용 일부만 표시됨 · 원문 ${Number(m.original_content_bytes).toLocaleString()} bytes</div>`
    : '';
  const opening = m.role === 'user'
    ? '<div class="message message-user">'
    : '<div class="message message-assistant">';
  return `
    ${opening}
      <div class="message-role">${roleLabel}</div>
      <div class="message-content">${escapeHtml(m.content)}</div>
      ${truncatedNote}
      <div class="message-actions">${buttons}</div>
    </div>
  `;
}

/**
 * R2-H08: 재생성 버튼은 세션의 마지막 완료된 어시스턴트 버블에만 노출한다.
 */
export function syncRegenerateButtons(messagesEl) {
  if (!messagesEl) return;
  messagesEl.querySelectorAll('.btn-regenerate').forEach(btn => btn.remove());
  const assistantBubbles = [...messagesEl.querySelectorAll('.message-assistant')];
  if (assistantBubbles.length === 0) return;
  const lastAssistant = assistantBubbles[assistantBubbles.length - 1];
  const msgId = lastAssistant.dataset.msgId;
  if (
    !msgId
    || lastAssistant.classList.contains('message-streaming')
    || lastAssistant.classList.contains('message-analyzing')
    || lastAssistant.classList.contains('message-error')
  ) {
    return;
  }
  const actions = lastAssistant.querySelector('.message-actions');
  if (!actions) return;
  const regenBtn = document.createElement('button');
  regenBtn.type = 'button';
  regenBtn.className = 'btn-regenerate';
  regenBtn.dataset.regenMsgId = msgId;
  regenBtn.textContent = '재생성';
  const anchor = actions.querySelector('.btn-retry-analysis')
    || actions.querySelector('.btn-rewind')
    || actions.querySelector('.turn-status');
  if (anchor) actions.insertBefore(regenBtn, anchor);
  else actions.appendChild(regenBtn);
}

export function bindMessageBubble(element, message) {
  element.dataset.msgId = message.id;
  const prompt = element.querySelector('.btn-show-prompt');
  if (prompt) prompt.dataset.promptMsgId = message.id;
  const result = element.querySelector('.btn-show-turn-result');
  if (result) result.dataset.turnMsgId = message.id;
  const retry = element.querySelector('.btn-retry-analysis');
  if (retry) retry.dataset.retryMsgId = message.id;
  const rewind = element.querySelector('.btn-rewind');
  if (rewind) rewind.dataset.rewindMsgId = message.id;
  const statusEl = element.querySelector('.turn-status');
  if (statusEl && message.turn_result_status) {
    const formatted = formatTurnResultStatus(message.turn_result_status);
    if (formatted) {
      statusEl.textContent = formatted.text;
      statusEl.classList.add(`turn-status-${formatted.modifier}`);
    } else {
      statusEl.remove();
    }
  }
}
