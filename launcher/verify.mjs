// Verify the unpacked runtime and package before the host commits the installation receipt.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { execFileSync } from "node:child_process";

const [npm, prefix, expectedDsh, expectedNode] = process.argv.slice(2);
if (process.versions.node !== expectedNode) {
  throw new Error(
    "Node.js version mismatch: " +
      process.versions.node +
      " (expected " +
      expectedNode +
      ")",
  );
}
const npmVersion = execFileSync(process.execPath, [npm, "--version"], {
  encoding: "utf8",
}).trim();
const root = join(prefix, "node_modules", "@deepseek-ai", "dsh");
const pkg = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
if (
  !npmVersion ||
  pkg.name !== "@deepseek-ai/dsh" ||
  pkg.version !== expectedDsh
) {
  throw new Error(
    "Check the installed npm and dsh versions. Expected " + expectedDsh,
  );
}
console.log(
  "Node.js " +
    process.versions.node +
    ", npm " +
    npmVersion +
    ", dsh " +
    pkg.version,
);
