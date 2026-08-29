// frontend/js/pages/chat_utils.js
// [v1.1.1] 채팅 공용 유틸리티 — 순환 import 방지용 분리 모듈
//
// chat_session.js와 chat_composer.js 모두에서 사용하는 공용 함수를
// 이 모듈에 분리하여 순환 의존성(Circular Dependency)을 방지한다.

import { escapeHtml } from '../api.js';

export const MAX_RENDERED_MESSAGES = 500;

export function enforceMessageDomLimit(container) {
  while (container.querySelectorAll('.message').length > MAX_RENDERED_MESSAGES) {
    container.querySelector('.message')?.remove();
  }
}

/**
 * [v1.0.0] 메시지 버블 HTML을 생성한다.
 * assistant 메시지에는 프롬프트 보기 버튼을 추가한다.
 * [v1.1.1] data-prompt-msg-id 이벤트 위임 방식
 */
export function renderMessageBubble(m) {
  const roleLabel = m.role === 'user' ? '👤 나' : '🤖 AI';
  let buttons = '';
  if (m.role === 'assistant') {
    buttons += '<button class="btn-show-prompt">🔍 프롬프트</button>';
    // [v1.2.0] 턴 후처리 결과 조회 버튼 추가
    buttons += '<button class="btn-show-turn-result" style="margin-left: 0.5rem;">🔍 턴 결과</button>';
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
      <div class="message-actions" style="margin-top: 0.3rem;">${buttons}</div>
    </div>
  `;
}

export function bindMessageBubble(element, message) {
  element.dataset.msgId = message.id;
  const prompt = element.querySelector('.btn-show-prompt');
  if (prompt) prompt.dataset.promptMsgId = message.id;
  const result = element.querySelector('.btn-show-turn-result');
  if (result) result.dataset.turnMsgId = message.id;
}
