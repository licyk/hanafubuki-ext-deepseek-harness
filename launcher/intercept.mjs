// Loaded into every Node process of the dsh tree by `NODE_OPTIONS=--import`
// (launch.py sets it): dsh itself (start-dsh.mjs, which runs dsh's program
// in its own process) and the opener child dsh spawns.
//
// dsh opens its web UI by resolving the npm `open` package in its own
// process (`import.meta.resolve('open')`) and importing that URL in a child
// (`node --input-type=module --eval ...`) whose environment it scrubs of
// names matching /KEY|PASSWORD|SECRET|TOKEN/i and `DSH_*`. This hook
// replaces the `open` installed under dsh's prefix with `open-stub.mjs`,
// which writes the URL to the launcher's channel file instead of starting a
// browser. Our variables survive the scrub: `HFX_DSH_*` matches neither.
//
// In dsh's own process (the launcher's child) it also watches stdout for
// dsh's `dsh web: <url>` line: the launcher's fallback when no opener runs
// (dsh skips it under SSH, or its config turns it off).
//
// Every other Node program dsh runs (tools, MCP servers) loads this too, so
// it does nothing outside dsh's prefix and without the channel.
import { appendFileSync, realpathSync } from "node:fs";
// A namespace import: a Node without `registerHooks` (before 22.15), which a
// tool dsh runs may pin, still loads this file and is left alone.
import * as nodeModule from "node:module";
import { sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const channel = process.env.HFX_DSH_OPEN_CHANNEL;
const prefix = process.env.HFX_DSH_PREFIX; // dsh's npm prefix: `core`

if (channel && prefix && typeof nodeModule.registerHooks === "function") {
  const fold = (url) =>
    process.platform === "win32" ? url.toLowerCase() : url;
  // Compare canonical filesystem URLs, not path spellings: Node resolves
  // macOS /var through /private/var but can retain Windows DOS 8.3 aliases.
  // Without a resolvable prefix, do not replace packages outside its scope.
  let scope = null;
  try {
    const canonical = realpathSync.native(prefix);
    scope = fold(pathToFileURL(canonical.endsWith(sep) ? canonical : canonical + sep).href);
  } catch { /* Missing/unavailable prefix: leave resolution unmodified. */ }
  const stub = new URL("./open-stub.mjs", import.meta.url).href;
  // The `open` package's entry: a file directly in a `node_modules/open/` under dsh's prefix.
  const isOpenEntry = (url) => {
    const folded = fold(url);
    const entry = /\/node_modules\/open\/[^/]+\.js$/;
    if (scope === null || !folded.startsWith("file:") || !entry.test(folded)) return false;
    try {
      const canonical = fold(pathToFileURL(realpathSync.native(fileURLToPath(url))).href);
      // Do not intercept a symlinked package whose actual files are outside dsh.
      return canonical.startsWith(scope) && entry.test(canonical);
    } catch { return false; }
  };

  nodeModule.registerHooks({
    resolve(specifier, context, nextResolve) {
      const resolved = nextResolve(specifier, context);
      // The stub imports the real package for what it does not intercept.
      if (context.parentURL?.startsWith(stub) || !isOpenEntry(resolved.url))
        return resolved;
      return {
        url: `${stub}?original=${encodeURIComponent(resolved.url)}`,
        format: "module",
        shortCircuit: true,
      };
    },
  });

  if (String(process.ppid) === process.env.HFX_DSH_LAUNCHER_PID) watchUrlLine();
}

function watchUrlLine() {
  const write = process.stdout.write;
  let pending = "";
  process.stdout.write = function (chunk, ...rest) {
    const held = pending;
    const text =
      pending +
      (typeof chunk === "string" ? chunk : Buffer.from(chunk).toString("utf8"));
    const end = text.lastIndexOf("\n") + 1;
    const tail = text.slice(end);
    // A ready line can span writes. Hold just that line so no prefix of its
    // login token reaches the executor's output before we see the newline.
    pending =
      tail && ("dsh web: ".startsWith(tail) || tail.startsWith("dsh web: "))
        ? tail
        : "";
    const output = text
      .slice(0, text.length - pending.length)
      .replace(/^dsh web: (https?:\/\/\S+)/gm, (_, url) => {
        report("printed", url);
        return "dsh web: " + url.split(/[?#]/, 1)[0];
      });
    return write.call(this, !held && output === text ? chunk : output, ...rest);
  };
}

function report(kind, url) {
  try {
    appendFileSync(
      channel,
      `${JSON.stringify({ kind, url, pid: process.pid })}\n`,
    );
  } catch {
    // The launcher is gone; nothing reads the channel any more.
  }
}
