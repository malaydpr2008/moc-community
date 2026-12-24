import assert from "node:assert/strict";
import { test } from "node:test";

import type { PhotoChoice } from "@moc-community/api-client";

import { canRetry, chosenFirst, findChoices, personPath, photoProblem, photosPath, programmesOf, stopsTheRest } from "./entry-photos.ts";

const card = (n: number, programme: string, more: Partial<PhotoChoice> = {}): PhotoChoice => ({
  entry_id: `e${n}`,
  game_id: programme,
  name: `Asha ${n}`,
  name_hi: `आशा ${n}`,
  game: "Songs",
  game_hi: "",
  group: "Solo",
  group_hi: "",
  number: `P-000${n}`,
  photos: 0,
  ...more,
});

test("the code opens the list in the language of the paper", () => {
  assert.equal(photosPath("en", "fair"), "/events/fair/photos");
  assert.equal(photosPath("hi", "fair"), "/hi/events/fair/photos");
  assert.equal(personPath("en", "fair", "P-0001"), "/events/fair/people/P-0001");
  assert.equal(personPath("hi", "fair", "P-0001"), "/hi/events/fair/people/P-0001");
});

test("what did not arrive can be sent again, what was refused cannot", () => {
  assert.equal(photoProblem(0, undefined), "not_sent");
  assert.equal(photoProblem(502, undefined), "not_sent");
  assert.equal(photoProblem(429, "throttled"), "too_many");
  assert.equal(photoProblem(401, undefined), "signed_out");
  assert.equal(photoProblem(409, "your_limit"), "your_limit");
  assert.equal(photoProblem(403, "you_are_stopped"), "you_are_stopped");
  assert.equal(photoProblem(400, "invalid_image"), "invalid_image");
  assert.deepEqual(["not_sent", "too_many", "your_limit", "invalid_image"].map(canRetry), [true, true, false, false]);
});

test("one bad photo does not stop the others, a closed list does", () => {
  assert.equal(stopsTheRest("invalid_image"), false);
  assert.equal(stopsTheRest("your_limit"), true);
  assert.equal(stopsTheRest("not_sent"), true);
});

test("the programmes of the event, each once", () => {
  const all = [card(1, "a"), card(2, "b"), card(3, "a")];
  assert.deepEqual(programmesOf(all).map((p) => p.game_id), ["a", "b"]);
});

test("the chosen programme comes first, the others keep their order", () => {
  const all = ["a", "b", "c"].map((entry_id) => ({ entry_id }));
  assert.deepEqual(chosenFirst(all, "c").map((e) => e.entry_id), ["c", "a", "b"]);
  assert.deepEqual(chosenFirst(all, null).map((e) => e.entry_id), ["a", "b", "c"]);
});

test("a participant is found by programme, by name in either language, or by number", () => {
  const all = [card(1, "a"), card(2, "b"), card(3, "a")];
  const ids = (text: string, programme = "") => findChoices(all, text, programme).map((c) => c.entry_id);
  assert.deepEqual(ids(""), ["e1", "e2", "e3"]);
  assert.deepEqual(ids("", "a"), ["e1", "e3"]);
  assert.deepEqual(ids("asha 2"), ["e2"]);
  assert.deepEqual(ids("आशा", "b"), ["e2"]);
  assert.deepEqual(ids("0003"), ["e3"]);
  assert.deepEqual(ids("nobody"), []);
});
