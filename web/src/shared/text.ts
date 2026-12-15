import en from "../../../locales/en.json";
import zh from "../../../locales/zh.json";

export type Key = keyof typeof en.frame;
export function translate(locale: string, key: Key, value?: string) {
  const text = (locale.startsWith("zh") ? zh : en).frame[key];
  return value === undefined ? text : text.replace("{value}", value);
}
export const message = (error: unknown) =>
  error instanceof Error ? error.message : String(error);
