import assert from "node:assert/strict";
import { test } from "node:test";

import { pick, pickField, pickShortName } from "./pick.ts";

test("each site shows its own language when both are filled", () => {
  assert.equal(pick("en", "Sports Day", "खेल दिवस"), "Sports Day");
  assert.equal(pick("hi", "Sports Day", "खेल दिवस"), "खेल दिवस");
});

test("a text in only one language shows on both sites", () => {
  assert.equal(pick("hi", "Sports Day", ""), "Sports Day");
  assert.equal(pick("en", "", "खेल दिवस"), "खेल दिवस");
  assert.equal(pick("en", "  ", undefined), "");
});

test("pickField reads the field and its _hi twin", () => {
  const festival = { title: "", title_hi: "उत्सव", venue: "Hall", venue_hi: undefined };
  assert.equal(pickField("en", festival, "title"), "उत्सव");
  assert.equal(pickField("hi", festival, "venue"), "Hall");
  assert.equal(pickField("hi", null, "title" as never), "");
});

test("the menu short name prefers the reader's own language", () => {
  const event = { title: "Annual Meet", title_hi: "वार्षिक मेला", short_name: "", short_name_hi: "मेला" };
  assert.equal(pickShortName("hi", event), "मेला");
  assert.equal(pickShortName("en", event), ""); // the menu shortens "Annual Meet"
  assert.equal(pickShortName("en", { ...event, title: "" }), "मेला");
});
