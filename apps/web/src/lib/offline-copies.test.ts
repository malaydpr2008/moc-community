import assert from "node:assert/strict";
import test from "node:test";

import { forgetAnswers, offlinePageRequest, removeKeptCopies } from "./offline-copies.ts";

function fakeStore(content: Record<string, string[]>) {
  const data = new Map(Object.entries(content).map(([k, urls]) => [k, new Set(urls)]));
  const store = {
    keys: async () => [...data.keys()],
    delete: async (name: string) => data.delete(name),
    open: async (name: string) => ({
      keys: async () => [...(data.get(name) ?? [])].map((url) => ({ url })),
      delete: async (request: { url: string }) => data.get(name)?.delete(request.url) ?? false,
    }),
  } as unknown as CacheStorage;
  const left = () => Object.fromEntries([...data].map(([k, urls]) => [k, [...urls]]));
  return { store, left };
}

const site = "https://example.test";

test("the offline pages are asked for without cookies, each in its own language", () => {
  for (const [path, language] of [["/offline", "en"], ["/hi/offline", "hi"]]) {
    const asked = offlinePageRequest(new Request(site + path, { credentials: "same-origin" }));
    assert.equal(asked.url, site + path);
    assert.equal(asked.credentials, "omit");
    assert.equal(asked.headers.get("Accept-Language"), language);
  }
  const other = new Request(`${site}/icons/icon-192.png`);
  assert.equal(offlinePageRequest(other), other);
});

const stored = () =>
  fakeStore({
    apis: [`${site}/api/v1/people/1/`],
    "public-answers": [`${site}/api/v1/home/`],
    "control-page": [`${site}/work/events/fair/control`],
    pages: [`${site}/events/meet`],
    others: [`${site}/icons/icon-192.png`, `${site}/api/v1/me/`],
  });

test("a new version removes every kept answer and page, and leaves the files of the app", async () => {
  const { store, left } = stored();
  await removeKeptCopies(store);
  assert.deepEqual(left(), { others: [`${site}/icons/icon-192.png`] });
});

test("sign-out does the same and never fails", async () => {
  const { store, left } = stored();
  await forgetAnswers(store);
  assert.deepEqual(left(), { others: [`${site}/icons/icon-192.png`] });
  await forgetAnswers({
    keys: async () => {
      throw new Error("blocked");
    },
  } as unknown as CacheStorage);
});
