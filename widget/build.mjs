// Bundles the loader and the pages. Nothing from node_modules ends up in dist.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { build, transform } from "esbuild";

process.chdir(import.meta.dirname);
const { version } = JSON.parse(readFileSync("package.json", "utf8"));
const LIMIT = 8 * 1024;
const cssText = {
  name: "css-text",
  setup(on) {
    on.onLoad({ filter: /loader\.css$/ }, async ({ path }) => ({
      contents: (await transform(readFileSync(path, "utf8"), { loader: "css", minify: true })).code.trim(), loader: "text",
    }));
  },
};
const common = { bundle: true, minify: true, write: false, target: "es2020", legalComments: "none", logLevel: "warning" };

const [loader, pages] = await Promise.all([
  build({ ...common, entryPoints: ["src/loader.ts"], format: "iife", plugins: [cssText] }),
  build({
    ...common, entryPoints: { form: "src/form.ts", sample: "src/sample.ts", mark: "src/mark.svg" }, format: "esm",
    outdir: "dist/assets", entryNames: "[name]-[hash]", loader: { ".svg": "copy" }, metafile: true,
  }),
]);

const script = loader.outputFiles[0].contents;
const packed = gzipSync(script).length;
if (packed > LIMIT) throw new Error(`The loader is ${packed} bytes compressed. The limit is ${LIMIT}.`);

rmSync("dist", { recursive: true, force: true });
mkdirSync("dist/assets", { recursive: true });
// A published version is pinned by integrity hashes on customer sites, so its bytes stay available for good.
// Copy dist/<version>.js to releases/ when it is first published.
for (const name of existsSync("releases") ? readdirSync("releases") : []) {
  const old = readFileSync(`releases/${name}`);
  if (name === `${version}.js` && !old.equals(script)) throw new Error(`${name} is already published. Raise the version.`);
  writeFileSync(`dist/${name}`, old);
}
const integrity = { version };
for (const name of ["v1.js", `${version}.js`]) writeFileSync(`dist/${name}`, script);
for (const name of readdirSync("dist").filter(name => name.endsWith(".js"))) {
  integrity[name] = "sha384-" + createHash("sha384").update(readFileSync(`dist/${name}`)).digest("base64");
}
writeFileSync("dist/integrity.json", JSON.stringify(integrity, null, 2) + "\n");

const names = {};
for (const file of pages.outputFiles) {
  const name = file.path.split(/[\\/]/).at(-1);
  writeFileSync(`dist/assets/${name}`, file.contents);
  names[name.replace(/-[A-Z0-9]+(?=\.\w+$)/i, "")] = name;
}
writeFileSync("dist/assets.json", JSON.stringify(names, null, 2) + "\n");
console.log(`loader ${script.length} bytes, ${packed} compressed`, names);
