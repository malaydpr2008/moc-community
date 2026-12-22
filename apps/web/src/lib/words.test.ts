import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

// The owner's word is "digitization" (ADR 0010): the old one made people think that this website
// decides who takes part.
const OLD_WORD = /\bregist(?:er|ers|ered|ering|ration|rations)\b|पंजी|रजिस्ट/i;

function texts(value: unknown, key = ""): [string, string][] {
  if (typeof value === "string") return [[key, value]];
  if (!value || typeof value !== "object") return [];
  return Object.entries(value).flatMap(([k, v]) => texts(v, key ? `${key}.${k}` : k));
}

for (const language of ["en", "hi"]) {
  test(`no text of ${language}.json speaks of registration`, () => {
    const file = new URL(`../../messages/${language}.json`, import.meta.url);
    const found = texts(JSON.parse(readFileSync(file, "utf8"))).filter(([, text]) => OLD_WORD.test(text));
    assert.deepEqual(found, []);
  });

  // The site gives no invoices (ADR 0012). The word "बिल" also starts "बिल्कुल".
  test(`no text of ${language}.json offers an invoice`, () => {
    const file = new URL(`../../messages/${language}.json`, import.meta.url);
    const found = texts(JSON.parse(readFileSync(file, "utf8"))).filter(([, text]) =>
      /\binvoices?\b|बिल(?![\u0900-\u097f])/i.test(text),
    );
    assert.deepEqual(found, []);
  });
}

test("no fixed text or link in the code speaks of registration", () => {
  const src = new URL("../", import.meta.url);
  const found: string[] = [];
  for (const path of readdirSync(src, { recursive: true, encoding: "utf8" })) {
    if (!/\.tsx?$/.test(path) || /\.test\.ts$/.test(path)) continue;
    const code = readFileSync(new URL(path.replaceAll("\\", "/").replaceAll("[", "%5B").replaceAll("]", "%5D"), src), "utf8");
    code.split(/\r?\n/).forEach((line, i) => {
      if (/^\s*(\/\/|\{?\/?\*)/.test(line)) return;
      if (/पंजी|\bRegist(?:er|ered|ration|rations)\b[ :/]|[}"'`]\/register\b|\}\/register\b/.test(line)) found.push(`${path}:${i + 1}`);
    });
  }
  assert.deepEqual(found, []);
});
