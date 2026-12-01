/**
 * The box the host gave this page, and the window it is shown in.
 *
 * A frame cannot measure its own place: the host sizes the iframe to the height
 * the page reports, so `innerHeight`, `visualViewport.height` and every `vh` are
 * that report coming back — measured here, a 300px iframe says 300 and a 500px
 * one says 500 — and a page that scales to them climbs with each answer instead
 * of settling. `layout()` says the box outright, and for a management section
 * it says the one thing that matters: `height` is `null`, because the host's
 * scrolling body is exactly as tall as the page. A section therefore cannot
 * know its panel's height at all.
 *
 * What it can know is the window it is running in, which the frame cannot move:
 * `screen.availHeight` is the same whatever the iframe is (300px or 500px both
 * report 600 here), so it is the one measurement a page may scale itself to.
 * `useWindowHeight` keeps it in `--frame-window-height`, and the pages size
 * their one list from it — the list fills the panel at a normal window size and
 * shrinks with a small one, instead of a fixed slice of rows.
 */

import { readonly, ref } from "vue";
import * as client from "@hanafubuki/extension-sdk/frame";
import type { FrameLayout } from "@hanafubuki/extension-sdk/frame";

const box = ref<FrameLayout | null>(client.layout());
const stop = client.onLayout((next) => (box.value = next));

/** The box as the host reports it, kept current. */
export function useFrameBox() {
  return readonly(box);
}

// The listener outlives a component (it belongs to the document), so it is
// released with the page rather than with whichever section asked first.
if (typeof window !== "undefined") window.addEventListener("pagehide", stop, { once: true });

export type { FrameLayout };
