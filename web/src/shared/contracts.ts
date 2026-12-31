export interface Status {
  instanceId: string;
  identity: string;
  revision: number;
  values: Record<string, unknown>;
  locale: string;
  running: boolean;
  installed: string | null;
  engine: string | null;
  preview: boolean;
  node: string | null;
  npm: string | null;
  nodeSource: "managed" | "own" | "prefix";
  nodePath: string;
  nodeVersion: string | null;
  recordedNode: string | null;
  core: string;
  registry: string | null;
  homePath: string | null;
  agentsPath: string | null;
  canCopyHome: boolean;
  legacySelector: boolean;
}
export interface Version {
  version: string;
  preview: boolean;
  disabled: string;
  date: string | null;
  engine?: string | null;
  deprecated?: string | null;
  lts?: string;
  npm?: string;
}
export interface Catalog {
  latest?: string | null;
  hasUpdate?: boolean;
  platform?: string;
  rows: Version[];
}
