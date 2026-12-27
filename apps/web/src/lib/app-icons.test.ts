import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

// Chrome offers no installation when it cannot use the icons: a file is missing, or has another size than the
// manifest says. It tells nobody.
const file = (path: string) => new URL(`../../${path}`, import.meta.url);
const text = (path: string) => readFileSync(file(path), "utf8");
const NAMED_IN = ["src/app/manifest.ts", "src/app/[locale]/layout.tsx", "src/app/sw.ts"];
const named = new Set(NAMED_IN.flatMap((path) => [...text(path).matchAll(/"\/icons\/([^"]+)"/g)].map((found) => found[1])));

/** Width and height, from the first bytes of a PNG file. */
function pngSize(name: string): string {
  const bytes = readFileSync(file(`public/icons/${name}`));
  return `${bytes.readUInt32BE(16)}x${bytes.readUInt32BE(20)}`;
}

test("every icon the app names is there, and none is left over", () => {
  assert.deepEqual(readdirSync(file("public/icons")).sort(), [...named].sort());
});

test("every icon has the size that its name and the code say", () => {
  for (const name of named) {
    const side = /-(\d+)\.png$/.exec(name)?.[1];
    assert.equal(pngSize(name), `${side}x${side}`, name);
  }
  const said = NAMED_IN.flatMap((path) => [...text(path).matchAll(/"\/icons\/([^"]+)",\s*sizes: "(\d+x\d+)"/g)]);
  assert.equal(said.length, 6);
  for (const [, name, size] of said) assert.equal(pngSize(name), size, name);
});

test("the build does not prepare the name of the app, because it cannot know it", () => {
  assert.match(text("src/app/manifest.ts"), /^export const dynamic = "force-dynamic";$/m);
});

test("a phone with an older app still finds the icons of its alerts under their old addresses", () => {
  const moved = [...text("next.config.ts").matchAll(/source: "\/icons\/([^"]+)", destination: "\/icons\/([^"]+)"/g)];
  assert.deepEqual(moved.map((found) => found[1]), ["icon-192.png", "logo-192.png", "alert-96.png"]);
  for (const [, old, now] of moved) assert.ok(!named.has(old) && named.has(now), old);
});
