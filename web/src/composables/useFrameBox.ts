/**
 * The box the host gave this page, from the frame client's `layout`.
 *
 * A frame cannot measure its own place: the host sizes the iframe to the height
 * the page reports, so `innerHeight` — and every `vh` — is that report coming
 * back, and a page that scales to it climbs with each answer. The host now says
 * the box outright (`layout()` / `onLayout`, protocol 1's `layout` message):
 * `width` and `height` in CSS pixels, `height` `null` where the page reports
 * its own, `scrolls` for who scrolls it, and `density` for its width tier.
 *
 * A management section is one of the `height: null` places: the host's
 * scrolling body is exactly as tall as the page, so the page is as tall as its
 * content and cannot know the panel's height. That is why a section here caps
 * its list rather than filling a box — the width, which the host does give, is
 * what these pages lay themselves out by.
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
