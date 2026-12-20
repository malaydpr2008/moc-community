import assert from "node:assert/strict";
import { test } from "node:test";

import { buildNavigation, eventShortName, isActivePath, showSyncBadge } from "./nav.ts";

const event = { slug: "annual-meet", title: "Annual Sports and Culture Meet", shortName: "" };

test("a visitor sees no workspace, no profile menu, and sign in under Me", () => {
  const nav = buildNavigation({ currentEvent: null, signedIn: false, isStaff: false });
  assert.deepEqual(
    nav.main.map((i) => i.key),
    ["home", "events", "winners", "stats", "about"],
  );
  assert.deepEqual(
    nav.bottom.map((i) => i.key),
    ["home", "events", "stats", "me"],
  );
  assert.equal(nav.bottom.at(-1)?.href, "/auth/login");
  assert.deepEqual(nav.profile, []);
  assert.ok(!JSON.stringify(nav).includes("workspace"));
});

test("the current event comes second, with a short name on the phone bar", () => {
  const nav = buildNavigation({ currentEvent: event, signedIn: false, isStaff: false });
  assert.equal(nav.main[1]?.key, "currentEvent");
  assert.equal(nav.main[1]?.href, "/events/annual-meet");
  assert.equal(nav.main[1]?.label, "Annual Sports and Cultu…");
  assert.equal(nav.bottom[1]?.label, "Annual");
  assert.ok(nav.bottom.length <= 5);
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

test("the ☰ menu holds Winners, About, Stats and Find samaj people", () => {
  const nav = buildNavigation({ currentEvent: null, signedIn: false, isStaff: false });
  assert.deepEqual(
    nav.more.map((i) => i.key),
    ["winners", "about", "stats", "members"],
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
  assert.equal(isActivePath("/events/x/schedule", "/events/x"), true);
  assert.equal(isActivePath("/me", "/me#my-entries"), true);
});
