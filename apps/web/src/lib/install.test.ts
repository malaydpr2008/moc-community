import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// Whether a page can be installed is seen only in a real browser: Lighthouse and search engines get other pages.
const PHONES = {
  "Chrome on Android":
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36",
  "Samsung Internet":
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/29.0 Chrome/136.0.0.0 Mobile Safari/537.36",
  "Safari on an iPhone":
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1",
};

test("every phone gets the lines for installing the app in the head of the page", () => {
  const config = readFileSync(new URL("../../next.config.ts", import.meta.url), "utf8");
  const wanted = /^\s*htmlLimitedBots: \/(.+)\/,$/m.exec(config)?.[1];
  assert.ok(wanted, "next.config.ts has no htmlLimitedBots");
  for (const [phone, userAgent] of Object.entries(PHONES)) {
    assert.ok(new RegExp(wanted, "i").test(userAgent), phone);
  }
});
