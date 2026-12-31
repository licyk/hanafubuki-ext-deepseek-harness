import type { Component } from "vue";

// v2 SDK exposes a subset of the native UI on its typed module. Additional
// documented host UI exports remain available through the runtime object.
export function hostComponent(key: "ui" | "lucide", name: string): Component {
  const runtime = (globalThis as typeof globalThis & { __hanafubukiRuntime?: Record<string, Record<string, Component>> }).__hanafubukiRuntime;
  const component = runtime?.[key]?.[name];
  if (!component) throw new Error("Missing host component: " + name);
  return component;
}
export const SectionShell = hostComponent("ui", "SectionShell");
export const InfoBar = hostComponent("ui", "InfoBar");
export const RefreshButton = hostComponent("ui", "RefreshButton");
export const UpdateHint = hostComponent("ui", "UpdateHint");
export const VersionEntryList = hostComponent("ui", "VersionEntryList");
export const AsyncRegion = hostComponent("ui", "AsyncRegion");
export const PanelHeader = hostComponent("ui", "PanelHeader");
export const SettingsGroup = hostComponent("ui", "SettingsGroup");
export const SettingsRow = hostComponent("ui", "SettingsRow");
export const SettingsSwitch = hostComponent("ui", "SettingsSwitch");
export const ExtensionIcon = hostComponent("ui", "ExtensionIcon");
export interface VersionListEntry {
  id: string;
  isCurrent: boolean;
  badges?: string[];
  switchTitle: string;
  disabledReason?: string;
}

export const SelectionDialog = hostComponent("ui", "SelectionDialog");
export const ConfirmDialog = hostComponent("ui", "ConfirmDialog");
export const StatusBadge = hostComponent("ui", "StatusBadge");
export const BaseInput = hostComponent("ui", "BaseInput");
export const useDeferredPresence = (globalThis as any).__hanafubukiRuntime.ui.useDeferredPresence as <T>(source: () => T | null | undefined | false, clear?: () => void) => { readonly present: boolean; readonly open: boolean; readonly value: T | null; closed(): void };
