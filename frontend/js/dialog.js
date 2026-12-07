// frontend/js/dialog.js
// 중첩 다이얼로그 스택 지원 포커스 트랩 / Esc 닫기 / 포커스 복원 컨트롤러 (FD-13)
// #settings-panel 위에서 하위 생성/편집 모달을 열어도 부모 패널을 닫지 않고
// 최상위 다이얼로그만 Tab/Esc를 처리한 뒤 닫힘 시 부모 포커스를 정확히 복원한다.

const dialogStack = [];
let documentKeydownBound = false;

const FOCUSABLE_SELECTOR = [
  'button:not([disabled])',
  'input:not([disabled])',
  'textarea:not([disabled])',
  'select:not([disabled])',
  'summary',
  'a[href]',
  '[tabindex]:not([tabindex="-1"])',
].join(', ');

function restoreFocus(target) {
  if (target instanceof HTMLElement && target.isConnected) target.focus();
}

function getTopController() {
  return dialogStack.length ? dialogStack[dialogStack.length - 1] : null;
}

function onDocumentKeydown(event) {
  const top = getTopController();
  if (!top) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    top.close();
    return;
  }
  if (event.key === 'Tab') {
    const items = top.getFocusable();
    if (!items.length) {
      event.preventDefault();
      top.modal.focus();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    // 비포커스 여백 클릭·목록 재렌더 등으로 포커스가 모달 밖(body 등)으로 이탈했으면 즉시 회수한다.
    if (!top.modal.contains(active)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
      return;
    }
    if (event.shiftKey && (active === first || active === top.modal)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }
}

function syncDocumentKeydownListener() {
  if (dialogStack.length > 0 && !documentKeydownBound) {
    document.addEventListener('keydown', onDocumentKeydown, true);
    documentKeydownBound = true;
  } else if (dialogStack.length === 0 && documentKeydownBound) {
    document.removeEventListener('keydown', onDocumentKeydown, true);
    documentKeydownBound = false;
  }
}

export function getTopDialogModal() {
  return getTopController()?.modal || null;
}

export function isDialogOpen(modal) {
  return dialogStack.some(entry => entry.modal === modal);
}

export function closeDialog(modal, { remove = false, restore = true } = {}) {
  const index = dialogStack.findIndex(entry => entry.modal === modal);
  if (index !== -1) {
    dialogStack[index].close({ remove, restore });
    return;
  }
  if (!modal) return;
  if (remove) modal.remove();
  else modal.style.display = 'none';
}

export function closeActiveDialog({ restore = true } = {}) {
  const top = getTopController();
  if (!top) return false;
  top.close({ restore });
  return true;
}

export function closeChildDialogs({ preserveModal = null, restore = false } = {}) {
  while (dialogStack.length > 0) {
    const top = getTopController();
    if (preserveModal && top.modal === preserveModal) break;
    top.close({ remove: Boolean(top.removeOnClose), restore });
  }
}

export function activateDialog(
  modal,
  { initialFocus = null, label = '대화상자', labelledBy = null, onClose = null, removeOnClose = false } = {},
) {
  const existingIdx = dialogStack.findIndex(entry => entry.modal === modal);
  if (existingIdx !== -1) {
    dialogStack[existingIdx].cleanup({ restore: false });
  }

  const returnFocus = document.activeElement;
  modal.role = 'dialog';
  modal.ariaModal = 'true';
  modal.tabIndex = -1;
  if (labelledBy) {
    modal.setAttribute('aria-labelledby', labelledBy);
    modal.removeAttribute('aria-label');
  } else {
    modal.ariaLabel = label;
  }

  let closed = false;
  const getFocusable = () => [...modal.querySelectorAll(FOCUSABLE_SELECTOR)]
    .filter(el => el.offsetParent !== null || el === document.activeElement);

  const cleanup = ({ restore = true, invokeOnClose = true } = {}) => {
    if (closed) return;
    closed = true;
    attrObserver.disconnect();
    detachObserver.disconnect();
    const idx = dialogStack.findIndex(entry => entry.modal === modal);
    if (idx !== -1) dialogStack.splice(idx, 1);
    syncDocumentKeydownListener();
    if (invokeOnClose && typeof onClose === 'function') {
      try { onClose(); } catch { /* ignore cleanup callback error */ }
    }
    if (restore) restoreFocus(returnFocus);
  };

  const close = ({ remove = removeOnClose, restore = true } = {}) => {
    cleanup({ restore, invokeOnClose: true });
    if (remove) modal.remove();
    else modal.style.display = 'none';
  };

  const attrObserver = new MutationObserver(() => {
    if (!modal.isConnected || modal.hidden || modal.style.display === 'none') {
      cleanup({ restore: true, invokeOnClose: true });
    }
  });
  attrObserver.observe(modal, {
    attributes: true,
    attributeFilter: ['hidden', 'style'],
  });

  const detachObserver = new MutationObserver(() => {
    if (!modal.isConnected) {
      cleanup({ restore: true, invokeOnClose: true });
    }
  });
  detachObserver.observe(document.body, {
    childList: true,
    subtree: true,
  });

  const controller = { modal, close, cleanup, getFocusable, removeOnClose };
  dialogStack.push(controller);
  syncDocumentKeydownListener();

  const target = (initialFocus ? modal.querySelector(initialFocus) : null) || getFocusable()[0] || modal;
  target?.focus();
  return controller;
}
