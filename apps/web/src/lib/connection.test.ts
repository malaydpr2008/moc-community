import assert from "node:assert/strict";
import test from "node:test";

import { OFFLINE_REPLY, orOffline } from "./connection.ts";

test("a failed connection becomes an ordinary 'offline' answer", async () => {
  const reply = await orOffline(Promise.reject(new TypeError("Failed to fetch")));
  assert.deepEqual(reply, OFFLINE_REPLY);
});

test("an answer from the site is passed on, also a refusal", async () => {
  const refusal = { ok: false, status: 409, data: null, error: "full" };
  assert.equal(await orOffline(Promise.resolve(refusal)), refusal);
});

test("other errors are not hidden", async () => {
  await assert.rejects(orOffline(Promise.reject(new Error("bug"))), /bug/);
});
