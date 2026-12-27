import assert from "node:assert/strict";
import { test } from "node:test";

import {
  activeNavKey,
  backHref,
  buildNavigation,
  eventSlugOf,
  isActivePath,
  showSyncBadge,
  type NavEvent,
} from "./nav.ts";

const event: NavEvent = {
  slug: "annual-meet",
  isCurrent: true,
  sections: { schedule: false, winners: false, info: false },
};
const keys = (items: { key: string }[]) => items.map((i) => i.key);

test("without an event the menu is about the site", () => {
  const nav = buildNavigation({ event: null, signedIn: false, isStaff: false });
  assert.deepEqual(keys(nav.main), ["home", "events", "winners"]);
  assert.deepEqual(keys(nav.bottom), ["home", "events", "winners", "me"]);
  assert.equal(nav.bottom.at(-1)?.href, "/auth/login");
  assert.deepEqual(nav.profile, []);
  assert.ok(!JSON.stringify(nav).includes("workspace"));
});

test("before the event nothing empty is offered: only Event, Participants and Me", () => {
  const nav = buildNavigation({ event, signedIn: false, isStaff: false });
  assert.deepEqual(keys(nav.bottom), ["event", "participants", "me"]);
  assert.equal(nav.main[0]?.href, "/");
  assert.equal(nav.main[1]?.href, "/events/annual-meet/participants");
  assert.deepEqual(keys(nav.more), ["allEvents", "winners", "about", "members"]);
});

test("Schedule and Results appear by themselves, and there are never more than five places", () => {
  const nav = buildNavigation({
    event: { ...event, sections: { schedule: true, winners: true, info: true } },
    signedIn: true,
    isStaff: true,
  });
  assert.deepEqual(keys(nav.bottom), ["event", "schedule", "participants", "results", "me"]);
  assert.equal(nav.bottom[3]?.href, "/events/annual-meet/winners");
  assert.ok(keys(nav.more).includes("info"));
});

test("with news and results there are still five places: Me is the first in the ☰ menu", () => {
  const menu = (sections: NavEvent["sections"], signedIn = false) =>
    buildNavigation({ event: { ...event, sections }, signedIn, isStaff: false });
  const nav = menu({ schedule: true, news: true, winners: true });
  assert.deepEqual(keys(nav.bottom), ["event", "schedule", "news", "participants", "results"]);
  assert.equal(nav.bottom[2]?.href, "/events/annual-meet/news");
  assert.deepEqual(nav.more[0], { key: "me", href: "/auth/login" });
  assert.equal(menu({ schedule: true, news: true, winners: true }, true).more[0]?.href, "/me");
  // As long as there is room, it stays in the bar.
  const early = menu({ schedule: true, news: true });
  assert.deepEqual(keys(early.bottom), ["event", "schedule", "news", "participants", "me"]);
  assert.ok(!keys(early.more).includes("me"));
  assert.equal(activeNavKey("/events/annual-meet/news/1", event), "news");
  assert.equal(backHref("/events/annual-meet/news/1", event), "/events/annual-meet/news");
  assert.equal(backHref("/events/annual-meet/news", event), "/");
  assert.equal(backHref("/events/annual-meet/matches/1", event), "/events/annual-meet/schedule");
});

test("the phone bar and the computer menu hold the same places", () => {
  const nav = buildNavigation({ event, signedIn: true, isStaff: false });
  assert.deepEqual(keys(nav.main), keys(nav.bottom).filter((k) => k !== "me"));
});

test("another event keeps its own address and offers the way home", () => {
  const nav = buildNavigation({ event: { ...event, isCurrent: false }, signedIn: false, isStaff: false });
  assert.equal(nav.main[0]?.href, "/events/annual-meet");
  assert.equal(nav.more[0]?.key, "home");
});

test("a member gets a profile menu; only staff get Workspace", () => {
  const member = buildNavigation({ event, signedIn: true, isStaff: false });
  assert.deepEqual(keys(member.profile), ["me", "myEntries", "members"]);
  const staff = buildNavigation({ event, signedIn: true, isStaff: true });
  assert.equal(staff.profile.at(-1)?.key, "workspace");
  assert.equal(staff.bottom.at(-1)?.href, "/me");
});

test("connection badge: only without internet or when something is left on the phone", () => {
  assert.equal(showSyncBadge({ isOnline: true, leftCount: 0 }), false);
  assert.equal(showSyncBadge({ isOnline: false, leftCount: 0 }), true);
  assert.equal(showSyncBadge({ isOnline: true, leftCount: 2 }), true);
});

test("the place in the menu follows the address", () => {
  assert.equal(activeNavKey("/", event), "event");
  assert.equal(activeNavKey("/events/annual-meet", event), "event");
  assert.equal(activeNavKey("/events/annual-meet/activities/x", event), "event");
  assert.equal(activeNavKey("/events/annual-meet/people/P-0007", event), "participants");
  assert.equal(activeNavKey("/events/annual-meet/participants", event), "participants");
  assert.equal(activeNavKey("/events/annual-meet/monitor", event), "schedule");
  assert.equal(activeNavKey("/events/annual-meet/winners", event), "results");
  assert.equal(activeNavKey("/me", event), "me");
  assert.equal(activeNavKey("/events", event), null);
  assert.equal(activeNavKey("/events", null), "events");
  assert.equal(activeNavKey("/", null), "home");
});

test("the back arrow goes one step up", () => {
  assert.equal(backHref("/", event), null);
  assert.equal(backHref("/work/events", event), null);
  assert.equal(backHref("/events/annual-meet/digitize", event), "/");
  assert.equal(backHref("/events/annual-meet/digitize/status", event), "/events/annual-meet/digitize");
  assert.equal(backHref("/events/annual-meet/people/P-0007", event), "/events/annual-meet/participants");
  assert.equal(backHref("/events/old/winners", event), "/events/old");
  assert.equal(backHref("/events/annual-meet/winners/1", event), "/events/annual-meet/winners");
  assert.equal(backHref("/events/annual-meet/photos/1", event), "/");
  assert.equal(backHref("/events/old", event), "/events");
  assert.equal(backHref("/about", event), "/");
});

test("addresses", () => {
  assert.equal(eventSlugOf("/events/a%20b/x"), "a b");
  assert.equal(eventSlugOf("/events"), null);
  assert.equal(isActivePath("/", "/"), true);
  assert.equal(isActivePath("/events/x", "/"), false);
  assert.equal(isActivePath("/events/x/winners", "/events/x"), true);
  assert.equal(isActivePath("/me", "/me#my-entries"), true);
});
