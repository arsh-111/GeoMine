import { type KeyboardEvent, useRef } from "react";

/** Native <dialog> as a modal: showModal() where available (falls back to the `open` attribute, e.g. jsdom),
 * Escape closes, and focus returns to the element that opened it. Spread `props` onto the <dialog>. */
export function useDialog() {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const restore = () => {
    opener.current?.focus();
    opener.current = null;
  };
  const open = () => {
    const d = ref.current;
    if (!d) return;
    opener.current = document.activeElement as HTMLElement | null;
    if (typeof d.showModal === "function") d.showModal();
    else {
      d.setAttribute("open", "");
      d.querySelector<HTMLElement>("button, [href], input")?.focus(); // what showModal() does natively
    }
  };
  const close = () => {
    const d = ref.current;
    if (d && typeof d.close === "function") d.close();
    else d?.removeAttribute("open");
    restore();
  };
  const props = {
    ref,
    onClose: restore, // native close (Escape in browsers, form method=dialog)
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      close();
    },
  };
  return { open, close, props };
}
