export const PAGES = ["versions", "node", "configuration"] as const;
export type PageId = (typeof PAGES)[number];
