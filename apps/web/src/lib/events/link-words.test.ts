import assert from "node:assert/strict";
import { test } from "node:test";

import type { CoverageCard } from "@moc-community/api-client";

import { cardTitle, placesOf } from "./link-words.ts";

const say = (key: string, values: Record<string, string | number> = {}) => [key, ...Object.values(values)].join(" ");
const photo = (name: string) => ({ id: name, number: name, name, name_hi: `${name}-hi`, village: "", village_hi: "", ratio: null });
const card = (more: object) =>
  ({ key: "x", kind: "PHOTOS", game: "Dance", game_hi: "Nritya", group: "Juniors", group_hi: "", photos: [], results: [], ...more }) as unknown as CoverageCard;

test("a photo is called by its programme and its people", () => {
  assert.equal(cardTitle(card({ photos: [photo("Asha")] }), "en", say), "Dance, Juniors: Asha");
  assert.equal(cardTitle(card({ photos: [photo("Asha"), photo("Ravi")] }), "en", say), "Dance, Juniors: coverage.two Asha Ravi");
  assert.equal(cardTitle(card({ photos: ["Asha", "Ravi", "Meera"].map(photo) }), "en", say), "Dance, Juniors: coverage.many Asha Ravi 1");
  assert.equal(cardTitle(card({ photos: [photo("Asha")] }), "hi", say), "Nritya, Juniors: Asha-hi");
});

test("winners say the places", () => {
  const places = [
    { rank: 1, name: "Asha", name_hi: "Asha-hi" },
    { rank: 2, name: "Ravi", name_hi: "" },
  ];
  const winners = card({ kind: "WINNERS", winners: { places } });
  assert.equal(cardTitle(winners, "en", say), "coverage.winners: Dance, Juniors");
  assert.equal(placesOf(winners, "en", say), "eventHome.placeName 1 Asha, eventHome.placeName 2 Ravi");
  assert.equal(placesOf(winners, "hi", say), "eventHome.placeName 1 Asha-hi, eventHome.placeName 2 Ravi");
  assert.equal(placesOf(card({}), "en", say), "");
});
