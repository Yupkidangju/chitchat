let activeDialogController = null;

function restoreFocus(target) {
  if (target instanceof HTMLElement && target.isConnected) target.focus();
}

export function closeDialog(modal, { remove = false, restore = true } = {}) {
  if (activeDialogController?.modal === modal) {
    activeDialogController.close({ remove, restore });
    return;
  }
  if (remove) modal.remove();
  else modal.style.display = 'none';
}

export function closeActiveDialog({ restore = true } = {}) {
  if (!activeDialogController) return false;
  activeDialogController.close({ restore });
  return true;
}

export function activateDialog(modal, { initialFocus = null, label = '대화상자' } = {}) {
  activeDialogController?.close({ restore: false });
  const returnFocus = document.activeElement;
  modal.role = 'dialog';
  modal.ariaModal = 'true';
  modal.ariaLabel = label;

  let closed = false;
  const focusable = () => [...modal.querySelectorAll(
    'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex="0"]',
  )];

  const cleanup = ({ restore = true } = {}) => {
    if (closed) return;
    closed = true;
    modal.removeEventListener('keydown', onKeydown);
    observer.disconnect();
    if (activeDialogController?.modal === modal) activeDialogController = null;
    if (restore) restoreFocus(returnFocus);
  };

  const close = ({ remove = false, restore = true } = {}) => {
    cleanup({ restore });
    if (remove) modal.remove();
    else modal.style.display = 'none';
  };

  const onKeydown = event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      close();
    } else if (event.key === 'Tab') {
      const items = focusable();
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  };

  const observer = new MutationObserver(() => {
    if (!modal.isConnected || modal.hidden || modal.style.display === 'none') {
      cleanup();
    }
  });
  observer.observe(document.body, {
    attributes: true,
    attributeFilter: ['hidden', 'style'],
    childList: true,
    subtree: true,
  });
  modal.addEventListener('keydown', onKeydown);

  activeDialogController = { modal, close };
  const target = initialFocus ? modal.querySelector(initialFocus) : focusable()[0];
  target?.focus();
  return activeDialogController;
}
