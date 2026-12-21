import assert from "node:assert/strict";
import test from "node:test";

import {
  forgetAnswers,
  mayKeepAnswer,
  PUBLIC_ANSWERS_CACHE,
  removeOldAnswers,
} from "./offline-copies.ts";

const answer = (rule: string | null, status = 200) =>
  new Response("{}", { status, headers: rule === null ? {} : { "Cache-Control": rule } });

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

test("only an answer the server marks public is kept", () => {
  assert.equal(mayKeepAnswer(answer("public, no-cache")), true);
  assert.equal(mayKeepAnswer(answer(null)), false);
  assert.equal(mayKeepAnswer(answer("private, no-store")), false);
  assert.equal(mayKeepAnswer(answer("public, no-store")), false);
  assert.equal(mayKeepAnswer(answer("no-cache")), false);
  assert.equal(mayKeepAnswer(answer("public, no-cache", 403)), false);
});

const site = "https://example.test";
const stored = () =>
  fakeStore({
    apis: [`${site}/api/v1/payment-receipts/1/image/`],
    others: [`${site}/events/meet`, `${site}/api/v1/me/`],
    [PUBLIC_ANSWERS_CACHE]: [`${site}/api/v1/home/`],
  });

test("a new version removes what old versions stored and keeps pages", async () => {
  const { store, left } = stored();
  await removeOldAnswers(store);
  assert.deepEqual(left(), {
    others: [`${site}/events/meet`],
    [PUBLIC_ANSWERS_CACHE]: [`${site}/api/v1/home/`],
  });
});

test("sign-out forgets every stored answer and never fails", async () => {
  const { store, left } = stored();
  await forgetAnswers(store);
  assert.deepEqual(left(), { others: [`${site}/events/meet`] });
  await forgetAnswers({
    keys: async () => {
      throw new Error("blocked");
    },
    delete: async () => {
      throw new Error("blocked");
    },
  } as unknown as CacheStorage);
});
