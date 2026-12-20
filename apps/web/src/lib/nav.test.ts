import assert from "node:assert/strict";
import { test } from "node:test";

import { buildNavigation, eventShortName, isActivePath, showSyncBadge } from "./nav.ts";

const event = { slug: "annual-meet", title: "Annual Sports and Culture Meet", shortName: "" };

test("a visitor sees 4 clear desktop links, 4 mobile tabs, and sign in under Me", () => {
  const nav = buildNavigation({ currentEvent: null, signedIn: false, isStaff: false });
  assert.deepEqual(
    nav.main.map((i) => i.key),
    ["home", "events", "winners", "about"],
  );
  assert.deepEqual(
    nav.bottom.map((i) => i.key),
    ["home", "events", "winners", "me"],
  );
  assert.equal(nav.bottom.at(-1)?.href, "/auth/login");
  assert.deepEqual(nav.profile, []);
  assert.ok(!JSON.stringify(nav).includes("workspace"));
  assert.ok(!JSON.stringify(nav).includes("stats"));
});

test("current event does not crowd primary bars (kept at 4 clean destinations)", () => {
  const nav = buildNavigation({ currentEvent: event, signedIn: false, isStaff: false });
  assert.equal(nav.main.length, 4);
  assert.equal(nav.bottom.length, 4);
});

test("a member gets a profile menu; only staff get Workspace", () => {
  const member = buildNavigation({ currentEvent: event, signedIn: true, isStaff: false });
  assert.deepEqual(
    member.profile.map((i) => i.key),
    ["me", "myEntries", "members"],
  );
  const staff = buildNavigation({ currentEvent: event, signedIn: true, isStaff: true });
  assert.equal(staff.profile.at(-1)?.key, "workspace");
  assert.equal(staff.bottom.at(-1)?.href, "/me");
});

test("the ☰ menu holds secondary destinations without repeating bottom bar tabs", () => {
  const nav = buildNavigation({ currentEvent: null, signedIn: false, isStaff: false });
  assert.deepEqual(
    nav.more.map((i) => i.key),
    ["about", "members"],
  );
});

test("sync badge: staff always, others only when waiting or offline", () => {
  assert.equal(showSyncBadge({ isStaff: true, isOnline: true, pendingCount: 0 }), true);
  assert.equal(showSyncBadge({ isStaff: false, isOnline: true, pendingCount: 0 }), false);
  assert.equal(showSyncBadge({ isStaff: false, isOnline: false, pendingCount: 0 }), true);
  assert.equal(showSyncBadge({ isStaff: false, isOnline: true, pendingCount: 2 }), true);
});

test("short names and active paths", () => {
  assert.equal(eventShortName({ title: "Meet", shortName: "Holi 27" }), "Holi 27");
  assert.equal(isActivePath("/", "/"), true);
  assert.equal(isActivePath("/events/x", "/"), false);
  assert.equal(isActivePath("/events/x/winners", "/events/x"), true);
  assert.equal(isActivePath("/me", "/me#my-entries"), true);
});
