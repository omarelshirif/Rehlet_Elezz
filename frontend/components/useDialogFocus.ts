import { useEffect, type RefObject } from "react";

const FOCUSABLE = "button, [href], input, select, textarea, video[controls], [tabindex]:not([tabindex='-1'])";

/**
 * What a dialog owes the keyboard while it is open: focus moves into it, Tab goes round its own
 * controls and not the page behind, and on closing focus goes back to whatever opened it.
 *
 * Focus lands on the dialog's first control, or on the dialog itself when it carries a
 * tabindex: a panel that opens on a search box would raise a phone's keyboard over itself.
 * The page behind stops scrolling only under a dialog that is laid over the screen (fixed);
 * a panel that drops from its button scrolls with the page.
 */
export function useDialogFocus(box: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const dialog = box.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const controls = () => Array.from(dialog.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (dialog.hasAttribute("tabindex")) dialog.focus();
    else controls()[0]?.focus();

    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Tab") return;
      const all = controls();
      const first = all[0];
      const last = all[all.length - 1];
      if (!first || !last) return;
      const at = document.activeElement;
      if (!dialog.contains(at) || at === dialog || (!event.shiftKey && at === last)) {
        event.preventDefault();
        (event.shiftKey && at === dialog ? last : first).focus();
      } else if (event.shiftKey && at === first) {
        event.preventDefault();
        last.focus();
      }
    };
    const coversScreen = getComputedStyle(dialog).position === "fixed";
    const scrolling = document.body.style.overflow;
    if (coversScreen) document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      if (coversScreen) document.body.style.overflow = scrolling;
      opener?.focus();
    };
  }, [box]);
}
