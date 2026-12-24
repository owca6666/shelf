// Bundles the app with esbuild and compiles Tailwind, writing hashed files to dist/.
import { createHash } from "node:crypto";
import { cpSync, globSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import esbuild from "esbuild";
import { compile } from "tailwindcss";

const require = createRequire(import.meta.url);
rmSync("dist", { recursive: true, force: true });
mkdirSync("dist/assets", { recursive: true });
cpSync("public", "dist", { recursive: true });

const js = await esbuild.build({
  entryPoints: ["src/main.tsx"], bundle: true, minify: true, format: "esm", target: "es2022", jsx: "automatic",
  outdir: "dist/assets", entryNames: "app-[hash]", metafile: true, legalComments: "none",
  define: { "process.env.NODE_ENV": '"production"' },
});
const jsFile = Object.keys(js.metafile.outputs)[0].replace("dist/", "");

const tw = await compile(readFileSync("src/styles.css", "utf8"), {
  base: resolve("src"),
  loadStylesheet: async (id, base) => {
    const path = id === "tailwindcss" ? require.resolve("tailwindcss/index.css") : resolve(base, id);
    return { path, base: dirname(path), content: readFileSync(path, "utf8") };
  },
});
// Anything in the source that could be a class name; Tailwind ignores the rest.
const words = new Set();
for (const f of globSync("src/**/*.tsx"))
  for (const m of readFileSync(f, "utf8").matchAll(/[^\s"'`{}<>;=]+/g)) words.add(m[0]);
const css = (await esbuild.transform(tw.build([...words]), { loader: "css", minify: true, target: "es2022" })).code;
const cssFile = `assets/app-${createHash("sha256").update(css).digest("hex").slice(0, 8)}.css`;
writeFileSync(`dist/${cssFile}`, css);

writeFileSync("dist/index.html", readFileSync("index.html", "utf8").replace("__CSS__", `/${cssFile}`).replace("__JS__", `/${jsFile}`));
console.log(`js ${(js.metafile.outputs[Object.keys(js.metafile.outputs)[0]].bytes / 1024) | 0} kB, css ${(css.length / 1024) | 0} kB`);
