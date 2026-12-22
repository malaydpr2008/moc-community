import assert from "node:assert/strict";
import { test } from "node:test";

import { checkLink } from "./whatsapp.ts";

const CHANNEL = "https://whatsapp.com/channel/0029VaTestTestTest1234";
const GROUP = "https://chat.whatsapp.com/TestGroupCode1234567AB";

test("links are cleaned", () => {
  for (const raw of [CHANNEL, ` ${CHANNEL}/ `, `${CHANNEL}?a=b#c`, CHANNEL.replace("//", "//www."), CHANNEL.slice(8)]) {
    assert.deepEqual(checkLink("channel", raw), { link: CHANNEL, problem: null });
  }
  for (const raw of [GROUP, `${GROUP}?mode=x`, GROUP.replace(".com/", ".com/invite/")]) {
    assert.deepEqual(checkLink("group", raw), { link: GROUP, problem: null });
  }
  assert.deepEqual(checkLink("group", " "), { link: "", problem: null });
});

test("a link in the wrong place is refused with its reason", () => {
  assert.equal(checkLink("channel", GROUP).problem, "other");
  assert.equal(checkLink("group", CHANNEL).problem, "other");
  for (const raw of [
    "hello",
    "javascript:alert(1)",
    CHANNEL.replace("https", "http"),
    "https://whatsapp.com.evil.test/channel/0029VaTestTestTest1234",
    "https://whatsapp.com@evil.test/channel/0029VaTestTestTest1234",
    "https://chat.whatsapp.com/",
    "https://wa.me/911234567890",
  ]) {
    assert.equal(checkLink("channel", raw).problem, "wrong", raw);
    assert.equal(checkLink("group", raw).problem, "wrong", raw);
  }
});
