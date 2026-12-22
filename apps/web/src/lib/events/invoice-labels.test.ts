import assert from "node:assert/strict";
import { test } from "node:test";

import {
  amountText,
  BLANK_AMOUNT,
  inLang,
  INVOICE_WORDS,
  payNote,
  rupees,
  whoDecidesNote,
  word,
} from "./invoice-labels.ts";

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

test("an amount the organizer decides is an empty space, never zero or free", () => {
  assert.equal(amountText("en", { amount: 0, isOpen: true }), BLANK_AMOUNT);
  assert.equal(amountText("en", { amount: 100, isOpen: false }), "₹100");
  assert.equal(amountText("en", { amount: 0, isOpen: false }), "Free");
  // Nobody can read from the paper that a person was freed from the fee, or why.
  assert.equal(Object.values(INVOICE_WORDS).some(([en]) => /no fee|honou?r|waive/i.test(en)), false);
});

test("the paper says that the organizer takes the money, not this website", () => {
  assert.match(whoDecidesNote("en", { en: "Test Group", hi: "" }), /set and taken by Test Group/);
  assert.match(whoDecidesNote("hi", { en: "", hi: "" }), /आयोजक/);
});

test("no word on the invoice says whether somebody paid", () => {
  assert.equal(Object.keys(INVOICE_WORDS).some((k) => /PAID|paidSoFar/.test(k)), false);
});
