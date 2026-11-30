/**
 * The browser's usable height, as a CSS custom property the page may scale to.
 *
 * A frame cannot ask how tall its host is: the host sizes the iframe to the
 * height the page reports, so `innerHeight` (and every `vh`) is that report
 * coming back, and a page that scales to it climbs with the answer it is about
 * to send (`docs/extension-protocol.md`, Frames). The display is not the frame,
 * though: `screen.availHeight` is the same whatever the iframe is, so it is the
 * one window measurement a page can trust, and it is what this keeps.
 *
 * The value is set on the document root as `--frame-window-height`; the
 * stylesheet's own fallback is a constant, so a page read before this runs is
 * laid out once rather than twice.
 */

import { onBeforeUnmount, onMounted } from "vue";

const PROPERTY = "--frame-window-height";
/** What the application's window chrome takes at the top and bottom of the display. */
const CHROME = 120;

function apply(): void {
  const available = screen.availHeight;
  // A display too short to be useful says nothing: leave the stylesheet's own.
  if (!Number.isFinite(available) || available <= 0) return;
  document.documentElement.style.setProperty(PROPERTY, `${Math.max(360, available - CHROME)}px`);
}

export function useWindowHeight(): void {
  onMounted(() => {
    apply();
    addEventListener("resize", apply);
  });
  onBeforeUnmount(() => removeEventListener("resize", apply));
}
