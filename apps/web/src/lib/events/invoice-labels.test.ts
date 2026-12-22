import assert from "node:assert/strict";
import { test } from "node:test";

import { payNote, inLang, INVOICE_WORDS, rupees, word } from "./invoice-labels.ts";

test("every word on the invoice is in English and Hindi", () => {
  for (const [key, [en, hi]] of Object.entries(INVOICE_WORDS)) {
    assert.match(en, /[A-Za-z]/, key);
    assert.match(hi, /[\u0900-\u097f]/, key);
  }
  assert.equal(word("both", "total"), "कुल / Total");
});

test("a text written in one language still shows in the other", () => {
  assert.equal(inLang("hi", "Name", ""), "Name");
  assert.equal(inLang("both", "Same", "Same"), "Same");
});

test("the note says to pay at the venue and names the organizer when it is known", () => {
  assert.match(payNote("en", { en: "Test Group", hi: "" }), /at the venue\. Test Group/);
  assert.match(payNote("hi", { en: "Test Group", hi: "परीक्षण समूह" }), /परीक्षण समूह/);
  assert.match(payNote("en", { en: "", hi: "" }), /paper receipt/);
  assert.equal(rupees(1100), "₹1,100");
});

test("no word on the invoice says whether somebody paid", () => {
  assert.equal(Object.keys(INVOICE_WORDS).some((k) => /PAID|paidSoFar/.test(k)), false);
});
