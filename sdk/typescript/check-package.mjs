// Install the actual tarball into a fresh project, with no registry or source checkout imports.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const consumer = mkdtempSync(join(tmpdir(), "openfda-vet-consumer-"));
const npm = (...args) => execFileSync(process.execPath, [process.env.npm_execpath, ...args], {
  encoding: "utf8",
});

try {
  const [packed] = JSON.parse(npm("pack", "--json", "--offline", "--pack-destination", consumer));
  writeFileSync(join(consumer, "package.json"), '{"private":true,"type":"module"}');
  npm("install", "--prefix", consumer, "--offline", "--ignore-scripts", "--no-fund",
    "--no-audit", join(consumer, packed.filename));
  writeFileSync(join(consumer, "smoke.mts"),
    'import { OpenFDAVet } from "openfda-vet";\nnew OpenFDAVet();\n');
  const options = { cwd: consumer, stdio: "inherit" };
  execFileSync("tsc", ["--strict", "--module", "NodeNext", "--target", "ES2020", "smoke.mts"], options);
  execFileSync(process.execPath, ["smoke.mjs"], options);
  console.log("Package installation, types and runtime import passed.");
} finally {
  rmSync(consumer, { recursive: true, force: true });
}
