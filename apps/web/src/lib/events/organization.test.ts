import assert from "node:assert/strict";
import { test } from "node:test";

import { organizationOf, paperTitle } from "./organization.ts";

const site = { nameEn: "Test Site", nameHi: "परीक्षा साइट", logoUrl: "/media/site/logo.png" };

test("an event stands under the name and the picture of its own organization", () => {
  assert.deepEqual(
    organizationOf(
      {
        organizer_name: " Test Society ",
        organizer_name_hi: "परीक्षा समिति",
        organizer_logo_url: "http://api:8000/media/festivals/emblem.png",
      },
      site,
    ),
    { en: "Test Society", hi: "परीक्षा समिति", picture: "/media/festivals/emblem.png", own: true },
  );
});

test("without a picture the name stands alone: the logo of the site is not mixed in", () => {
  assert.equal(organizationOf({ organizer_name: "Test Society", organizer_logo_url: null }, site).picture, null);
  assert.equal(organizationOf({ organizer_name_hi: "परीक्षा समिति" }, site).picture, null);
});

test("only an event that names nobody shows the site", () => {
  const standIn = { en: "Test Site", hi: "परीक्षा साइट", picture: "/media/site/logo.png", own: false };
  assert.deepEqual(organizationOf({ organizer_name: " ", organizer_name_hi: "" }, site), standIn);
  assert.deepEqual(organizationOf(null, site), standIn);
});

test("above a printed sheet the organization takes the place of the site", () => {
  const names = [site.nameEn, site.nameHi];
  assert.equal(paperTitle("Test Site", names, "Test Society"), "Test Society");
  assert.equal(paperTitle("Lists — Test Meet | Test Site", names, "Test Society"), "Lists — Test Meet | Test Society");
  assert.equal(paperTitle("सूची | परीक्षा साइट", names, "परीक्षा समिति"), "सूची | परीक्षा समिति");
  assert.equal(paperTitle("Another page", names, "Test Society"), "Another page");
  assert.equal(paperTitle("Lists | Test Site", names, ""), "Lists | Test Site");
});
