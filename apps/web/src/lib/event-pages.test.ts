import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

test("no page of an event is sent to a game of the same name", () => {
  const config = readFileSync(new URL("../../next.config.ts", import.meta.url), "utf8");
  const named = /EVENT_SUB_PAGES =\s*"([^"]+)"/.exec(config)?.[1]?.split("|") ?? [];
  const folder = new URL("../app/%5Blocale%5D/events/%5Bslug%5D/", import.meta.url);
  const pages = readdirSync(folder, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
  assert.ok(pages.includes("digitize"));
  assert.deepEqual(
    pages.filter((page) => !named.includes(page)),
    [],
  );
});
