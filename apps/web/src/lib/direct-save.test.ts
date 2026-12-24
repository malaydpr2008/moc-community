import assert from "node:assert/strict";
import { test } from "node:test";

import { NOT_REACHED, sendNow, SIGN_IN_AGAIN, TOO_OLD_MS, type DirectItem, type DirectReply } from "./direct-save.ts";

const NOW = 1_000_000;
const tap = (id: string, age = 0): DirectItem => ({ mutation_id: id, entity_id: `e-${id}`, direct_at: NOW - age });
const old = (id: string): DirectItem => ({ mutation_id: id, entity_id: `e-${id}` });
const applied = (items: DirectItem[]): DirectReply => ({
  ok: true,
  status: 200,
  error: null,
  data: { results: items.map((i) => ({ mutation_id: i.mutation_id, entity_id: i.entity_id, status: "APPLIED" })) },
});
const silent: DirectReply = { ok: false, status: 0, data: null, error: "offline" };

function run(batch: DirectItem[], replies: ((items: DirectItem[]) => DirectReply)[], online = () => true) {
  const asked: string[][] = [];
  const post = async (items: DirectItem[]) => {
    asked.push(items.map((i) => i.mutation_id));
    return replies[Math.min(asked.length, replies.length) - 1]!(items);
  };
  return sendNow(batch, post, { online, now: () => NOW, pause: async () => {} }).then((sent) => ({ ...sent, asked }));
}
const states = (sent: { results: { mutation_id: string; status: string; error_code?: string | null }[] }) =>
  Object.fromEntries(sent.results.map((r) => [r.mutation_id, r.error_code ?? r.status]));

test("a save that the server takes is confirmed after one request", async () => {
  const sent = await run([tap("a")], [applied]);
  assert.deepEqual(states(sent), { a: "APPLIED" });
  assert.equal(sent.asked.length, 1);
  assert.equal(sent.notReached, false);
});

test("a lost answer is asked for again with the same id", async () => {
  const sent = await run([tap("a")], [() => silent, applied]);
  assert.deepEqual(states(sent), { a: "APPLIED" });
  assert.deepEqual(sent.asked, [["a"], ["a"]]);
});

test("with no answer at all the save is refused and does not wait", async () => {
  const sent = await run([tap("a")], [() => silent]);
  assert.deepEqual(states(sent), { a: NOT_REACHED });
  assert.equal(sent.asked.length, 3);
  assert.equal(sent.notReached, true);
});

test("without internet a save is refused at once, without a request", async () => {
  const sent = await run([tap("a")], [applied], () => false);
  assert.deepEqual(states(sent), { a: NOT_REACHED });
  assert.equal(sent.asked.length, 0);
});

test("what an older app left on the phone keeps waiting and is never refused for the connection", async () => {
  assert.deepEqual(states(await run([old("o")], [applied], () => false)), { o: "TRY_AGAIN" });
  const sent = await run([old("o")], [() => silent]);
  assert.deepEqual(states(sent), { o: "TRY_AGAIN" });
  assert.equal(sent.asked.length, 1);
  assert.deepEqual(states(await run([old("o")], [applied])), { o: "APPLIED" });
});

test("signed out: a new save is refused, an old one stays", async () => {
  const sent = await run([tap("a"), old("o")], [() => ({ ...silent, status: 401 })]);
  assert.deepEqual(states(sent), { a: SIGN_IN_AGAIN, o: "TRY_AGAIN" });
  assert.equal(sent.signInAgain, true);
});

test("a save left behind by a closed page is not sent late", async () => {
  const sent = await run([tap("a", TOO_OLD_MS + 1), tap("b")], [applied]);
  assert.deepEqual(states(sent), { a: NOT_REACHED, b: "APPLIED" });
  assert.deepEqual(sent.asked, [["b"]]);
});

test("a busy server is asked again only for what it did not take", async () => {
  const half = (items: DirectItem[]): DirectReply => {
    const reply = applied(items);
    reply.data!.results[1]!.status = "TRY_AGAIN";
    return reply;
  };
  const sent = await run([tap("a"), tap("b")], [half, applied]);
  assert.deepEqual(states(sent), { a: "APPLIED", b: "APPLIED" });
  assert.deepEqual(sent.asked, [["a", "b"], ["b"]]);
});

test("the server's own refusal is passed on", async () => {
  const no = (items: DirectItem[]): DirectReply => {
    const reply = applied(items);
    Object.assign(reply.data!.results[0]!, { status: "REJECTED", error_code: "activity_not_live" });
    return reply;
  };
  assert.deepEqual(states(await run([tap("a")], [no])), { a: "activity_not_live" });
});
