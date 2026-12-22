import assert from "node:assert/strict";
import { test } from "node:test";

import { previewDescription, shareMessage } from "./share-text.ts";

const cut = (text: string, max: number) => text.slice(0, max);

test("a shared message has the platform line before the link", () => {
  assert.equal(
    shareMessage({ title: "Event", text: "2–3 January", line: "Platform line", url: "https://example.test/e" }),
    "Event — 2–3 January\nPlatform line\nhttps://example.test/e",
  );
});

test("an empty line or a repeated title leaves no gap", () => {
  assert.equal(
    shareMessage({ title: "Event", text: "Event", line: " ", url: "https://example.test/e" }),
    "Event\nhttps://example.test/e",
  );
});

test("a link preview keeps the line whole, however long the text is", () => {
  const long = previewDescription("word ".repeat(80), "Platform line", cut);
  assert.ok(long.endsWith(" · Platform line"));
  assert.ok(long.length <= 160);
  assert.equal(previewDescription("Text", "", cut), "Text");
  assert.equal(previewDescription("", "Platform line", cut), "Platform line");
  assert.equal(previewDescription("Platform line", "Platform line", cut), "Platform line");
});
