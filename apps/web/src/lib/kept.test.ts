import assert from "node:assert/strict";
import { test } from "node:test";

import { keep } from "./kept.ts";

const MINUTE = 60_000;

const later = () => {
  let done: (text: string) => void = () => {};
  let fail: () => void = () => {};
  const picture = new Promise<Buffer>((resolve, reject) => {
    done = (text) => resolve(Buffer.from(text));
    fail = () => reject(new Error("no picture"));
  });
  return { picture, done, fail };
};
const settle = () => new Promise((go) => setTimeout(go, 0));

test("many phones that ask at the same time get one picture, and a minute later a new one", async () => {
  let time = 0;
  let drawn = 0;
  const kept = keep<Buffer>({ most: 9, ms: MINUTE, now: () => time });
  const make = async () => Buffer.from(`${(drawn += 1)}`);
  const all = await Promise.all([1, 2, 3].map(() => kept("a", make)));
  assert.deepEqual(all.map(String), ["1", "1", "1"]);
  assert.equal(String(await kept("b", make)), "2");
  time = MINUTE - 1;
  assert.equal(String(await kept("a", make)), "1");
  time = MINUTE;
  assert.equal(String(await kept("a", make)), "3");
});

test("never more than two are made together, and the others follow in their order", async () => {
  const kept = keep<Buffer>({ most: 9, ms: MINUTE, atOnce: 2 });
  const works = ["a", "b", "c", "d"].map((key) => ({ key, ...later() }));
  const begun: string[] = [];
  const all = works.map(({ key, picture }) => kept(key, () => (begun.push(key), picture)));
  await settle();
  assert.deepEqual(begun, ["a", "b"]);
  works[1].done("b");
  await settle();
  assert.deepEqual(begun, ["a", "b", "c"]);
  // One that fails gives its place away too.
  const failed = assert.rejects(all[2]);
  works[2].fail();
  await failed;
  await settle();
  assert.deepEqual(begun, ["a", "b", "c", "d"]);
  works[0].done("a");
  works[3].done("d");
  assert.deepEqual((await Promise.all([all[0], all[1], all[3]])).map(String), ["a", "b", "d"]);
});

test("what went wrong or was not there is asked again, and only the newest stay in memory", async () => {
  const answers = keep<string | null>({ most: 9, ms: MINUTE });
  assert.equal(await answers("a", async () => null), null);
  assert.equal(await answers("a", async () => "now it is there"), "now it is there");
  const kept = keep<Buffer>({ most: 2, ms: MINUTE });
  await assert.rejects(kept("a", () => Promise.reject(new Error("no answer"))));
  await settle();
  assert.equal(String(await kept("a", async () => Buffer.from("second try"))), "second try");
  let drawn = 0;
  const count = (key: string) => kept(key, async () => Buffer.from(`${(drawn += 1)}`));
  await count("b");
  await count("c");
  assert.equal(String(await count("b")), "1");
  assert.equal(String(await kept("a", async () => Buffer.from("again"))), "again");
});
