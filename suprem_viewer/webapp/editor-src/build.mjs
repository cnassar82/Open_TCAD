// Build static/vendor/codemirror.js and its license file from the packages esbuild bundled.
import { build } from "esbuild";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";

const out = "../static/vendor/codemirror.js";
const result = await build({
  entryPoints: ["entry.js"], bundle: true, format: "esm", minify: true, target: "es2020",
  legalComments: "none", metafile: true, outfile: out,
  banner: { js: "/* CodeMirror 6 (MIT) and its dependencies, bundled for Open TCAD: see codemirror.LICENSE.txt; source: suprem_viewer/webapp/editor-src */" },
});

const packages = new Map();
for (const input of Object.keys(result.metafile.inputs)) {
  const m = /node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(input);
  if (!m || packages.has(m[1])) continue;
  const dir = join("node_modules", m[1]);
  const meta = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
  const file = ["LICENSE", "LICENSE.md", "LICENSE.txt"].map((f) => join(dir, f)).find(existsSync);
  if (!file) throw new Error(`${m[1]} has no license file`);
  packages.set(m[1], { version: meta.version, license: meta.license, text: readFileSync(file, "utf8").trim() });
}
const names = [...packages.keys()].sort();
const text = ["Third-party code in codemirror.js (built from suprem_viewer/webapp/editor-src):", "",
  ...names.map((n) => `  ${n} ${packages.get(n).version} (${packages.get(n).license})`), "",
  ...names.flatMap((n) => [`---- ${n}`, "", packages.get(n).text, ""])].join("\n");
writeFileSync(join(dirname(out), "codemirror.LICENSE.txt"), text);
console.log(`${out}: ${names.length} packages`);
