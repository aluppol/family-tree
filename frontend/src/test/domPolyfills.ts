import { vi } from 'vitest';

HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement): void {
  this.open = true;
};

HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement): void {
  this.open = false;
};

Element.prototype.scrollIntoView = vi.fn();

window.scrollTo = vi.fn();

HTMLCanvasElement.prototype.getContext = vi.fn(() => null);

Element.prototype.setPointerCapture = vi.fn();

Element.prototype.releasePointerCapture = vi.fn();

Element.prototype.hasPointerCapture = vi.fn(() => false);

window.matchMedia = (query: string): MediaQueryList => {
  const mediaQueryList = {
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: () => false,
  };
  return mediaQueryList;
};

window.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape' || event.defaultPrevented) {
    return;
  }
  const topmostDialog = [...document.querySelectorAll('dialog')].filter((dialog) => dialog.open).at(-1);
  if (topmostDialog?.dispatchEvent(new Event('cancel', { cancelable: true })) === true) {
    topmostDialog.close();
  }
});
