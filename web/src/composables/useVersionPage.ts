/**
 * A section's state: what the backend answered, what is in flight, and what
 * the section can ask it to do. The sections are separate frames — the host
 * shows one at a time — so each reads only what it shows: the status they all
 * state, plus its own read. A page's store and the pages are one per frame;
 * nothing here is shared between them.
 */

import { computed, ref } from "vue";
import * as client from "@hanafubuki/extension-sdk/frame";
import type { FrameError } from "@hanafubuki/extension-sdk/frame";

import type { DistTags, Status, UpdateCheck, Versions } from "../types";

/** How a failure reads: its kind, then what the host said. */
export function describeFailure(error: unknown): string {
  const failure = error as Partial<FrameError>;
  return failure?.message ? `${failure.kind ?? "failed"}: ${failure.message}` : String(error);
}

const status = ref<Status | null>(null);
const versions = ref<Versions | null>(null);
const distTags = ref<DistTags | null>(null);
const check = ref<UpdateCheck | null>(null);

const loading = ref(false);
const refreshing = ref(false);
const checking = ref(false);
const busy = ref(false);

/** The page's message, and whether it reports a failure rather than an outcome. */
const message = ref("");
const failed = ref(false);
/** What the last action was about, so a view can say where its failure came from. */
const scope = ref<"status" | "read" | "check" | "action">("status");

/** What this frame reads besides the status: its own list, and nothing it does not show. */
type Read = "versions" | "distTags" | "none";

function report(text: string, isFailure = false, from: typeof scope.value = "action"): void {
  message.value = text;
  failed.value = isFailure;
  scope.value = from;
}

/** `status`: what the instance runs, and its homes. */
async function readStatus(): Promise<void> {
  status.value = await client.call<Status>("status");
}

/** `versions`: the registry's catalogue, re-read when `refresh` asks for it. */
async function readVersions(refresh = false): Promise<void> {
  versions.value = await client.call<Versions>("versions", { refresh });
}

/** `distTags`: the tags the registry publishes, and the version each names now. */
async function readDistTags(refresh = false): Promise<void> {
  distTags.value = await client.call<DistTags>("distTags", { refresh });
}

/** This frame's own read, by name: the one thing it lists. */
async function readOwn(kind: Read, refresh = false): Promise<void> {
  if (kind === "versions") await readVersions(refresh);
  if (kind === "distTags") await readDistTags(refresh);
}

/**
 * `checkUpdate`: what an update would change. A check that cannot answer
 * leaves the rest of the page as it is — the catalogue and the switch
 * actions do not depend on it — so its failure is reported where the answer
 * would have been, not as a page-level error.
 */
async function readCheck(refresh = false): Promise<void> {
  if (status.value?.nodeSource === "prefix") return;
  checking.value = true;
  try {
    check.value = await client.call<UpdateCheck>("checkUpdate", { refresh });
  } catch (error) {
    check.value = null;
    report(describeFailure(error), true, "check");
  } finally {
    checking.value = false;
  }
}

/** What a section does when it opens: the status, its own read, and the check. */
async function load(kind: Read = "none"): Promise<void> {
  loading.value = true;
  message.value = "";
  failed.value = false;
  try {
    await readStatus();
    await readOwn(kind);
    await readCheck();
  } catch (error) {
    report(describeFailure(error), true, status.value ? "read" : "status");
  } finally {
    loading.value = false;
  }
}

/** The page's one refresh: the registry is read again, not its cache. */
async function refresh(kind: Read = "none"): Promise<void> {
  refreshing.value = true;
  message.value = "";
  failed.value = false;
  try {
    await readStatus();
    await readOwn(kind, true);
    await readCheck(true);
  } catch (error) {
    report(describeFailure(error), true, status.value ? "read" : "status");
  } finally {
    refreshing.value = false;
  }
}

/** The check on its own, which the versions view offers beside its verdict. */
async function checkNow(): Promise<void> {
  message.value = "";
  failed.value = false;
  await readCheck(true);
}

/**
 * Switches the instance to `version` (a version or a dist-tag). Only the
 * version travels: the recorded `nodeVersion` stays as the maintenance panel
 * left it, so a switch never moves the Node.js by accident.
 */
async function switchTo(version: string): Promise<void> {
  busy.value = true;
  message.value = "";
  failed.value = false;
  try {
    await client.updateInstance({ version });
    report(strings.value.started);
  } catch (error) {
    report(describeFailure(error), true, "action");
  } finally {
    busy.value = false;
  }
}

/** `copyHome`: copies the user's ~/.dsh and ~/.agents in, on a thread of the backend's own. */
async function copyHome(): Promise<void> {
  busy.value = true;
  message.value = "";
  failed.value = false;
  try {
    const answer = await client.call<{ notice: string }>("copyHome");
    report(answer.notice);
    if (status.value) status.value.copying = true;
  } catch (error) {
    report(describeFailure(error), true, "action");
  } finally {
    busy.value = false;
  }
}

// The application's language, which the host sends with the theme; the
// backend's answer stands in until it has.
const hostLocale = ref<string | null>(client.locale());
client.onLocale((locale) => (hostLocale.value = locale));

const locale = computed(() => {
  const chosen = hostLocale.value ?? status.value?.locale ?? "en";
  if (chosen === "en" || chosen === "zh") return chosen;
  return navigator.language.toLowerCase().startsWith("zh") ? "zh" : "en";
});

/** The backend's page strings, in the language the host is in. */
const strings = computed<Record<string, string>>(() => {
  const all = status.value?.strings ?? {};
  return { ...all.en, ...all[locale.value] };
});

function t(key: string, values: Record<string, string | number> = {}): string {
  const text = strings.value[key] ?? (key === "loading" ? "Loading…" : key);
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
}

export function useVersionPage() {
  return {
    status,
    versions,
    distTags,
    check,
    loading,
    refreshing,
    checking,
    busy,
    message,
    failed,
    scope,
    locale,
    strings,
    t,
    load,
    refresh,
    checkNow,
    switchTo,
    copyHome,
    readStatus,
    report,
  };
}

/** Whether the page has read anything yet: the views wait for it together. */
export const pageReady = computed(() => status.value !== null);

