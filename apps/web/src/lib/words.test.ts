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

// The site does not mention fees or money (ADR 0013). "जमा" also means "submitted", "छूट" also means
// "leave out" and "free" also has other meanings, so those words are only refused next to money.
const MONEY =
  /₹|\b(?:fees?|pays?|paid|paying|payments?|payable|cash|money|amounts?|rupees?|receipts?|refunds?|billing|waive[a-z]*|charges?|charged|costs?|prices?)\b|\bfree (?:entry|of charge)\b|\bfree\.|शुल्क|भुगतान|नकद|कैश शीट|कैश काउंटर|फ़ीस|फीस|राशि|पैसे|पैसा|रुपय|रसीद|मुफ़्त|मुफ्त/i;

for (const language of ["en", "hi"]) {
  test(`no text of ${language}.json is about money`, () => {
    const file = new URL(`../../messages/${language}.json`, import.meta.url);
    const found = texts(JSON.parse(readFileSync(file, "utf8"))).filter(([, text]) => MONEY.test(text));
    assert.deepEqual(found, []);
  });
}

/** Lines of the code that are not comments and match. */
function codeLines(pattern: RegExp): string[] {
  const src = new URL("../", import.meta.url);
  const found: string[] = [];
  for (const path of readdirSync(src, { recursive: true, encoding: "utf8" })) {
    if (!/\.tsx?$/.test(path) || /\.test\.ts$/.test(path)) continue;
    const name = path.replaceAll("\\", "/").replaceAll("[", "%5B").replaceAll("]", "%5D");
    readFileSync(new URL(name, src), "utf8").split(/\r?\n/).forEach((line, i) => {
      if (/^\s*(\/\/|\{?\/?\*)/.test(line)) return;
      if (pattern.test(line)) found.push(`${path}:${i + 1}`);
    });
  }
  return found;
}

test("no fixed text on a page or paper is about money", () => {
  assert.deepEqual(codeLines(/₹|शुल्क|भुगतान|नकद|\b(?:[Ff]ees?|[Cc]ash|[Pp]ay|[Pp]aid|[Pp]ayments?|[Rr]upees)\b|entry_fee|\bfee_/), []);
});

test("no fixed text or link in the code speaks of registration", () => {
  assert.deepEqual(
    codeLines(/पंजी|\bRegist(?:er|ered|ration|rations)\b[ :/]|[}"'`]\/register\b|\}\/register\b/),
    [],
  );
});

// Nothing waits on the phone any more (ADR 0022), so no text may promise it. Only what an older version
// of the app left behind still does, in the list behind the connection badge.
const WAITS = /sent (?:later|when)|sends? when|saved? on this (?:phone|device)|saves on this phone|will sync|when online|goes out by itself when|works? without internet|opens without|बाद में भेज|इंटरनेट आने पर भेज दिया|इंटरनेट मिलने पर|सिंक हो/i;
const LEFT_BEHIND = /^sync\.(?:authExpired|clear)/;

for (const language of ["en", "hi"]) {
  test(`no text of ${language}.json promises that something is sent later`, () => {
    const file = new URL(`../../messages/${language}.json`, import.meta.url);
    const found = texts(JSON.parse(readFileSync(file, "utf8"))).filter(([key, text]) => WAITS.test(text) && !LEFT_BEHIND.test(key));
    assert.deepEqual(found, []);
  });
}
