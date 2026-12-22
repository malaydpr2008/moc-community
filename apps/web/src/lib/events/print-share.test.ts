import assert from "node:assert/strict";
import test from "node:test";

import {
  formatBilingualLabel,
  formatCircularShareText,
  formatWhatsAppVerificationNotice,
  groupRowsForPublicPrint,
  groupRowsForStaffPrint,
  personNumbers,
  verificationDeadline,
} from "./print-share.ts";
import type { ParticipantSheetRow } from "./sheet-api.ts";

function makeRow(overrides: Partial<ParticipantSheetRow> = {}): ParticipantSheetRow {
  return {
    registration_id: "reg-1",
    module_id: "mod-1",
    module_slug: "game-a",
    activity_name: "Game A",
    activity_name_hi: "खेल क",
    play_format: "Singles",
    group_label: "Open",
    age_tier: "",
    category_id: "cat-1",
    category_name: "Open Singles",
    category_name_hi: "ओपन एकल",
    entry_type: "SOLO",
    player_name: "Asha Verma",
    player_name_hi: "आशा वर्मा",
    partner_team: "",
    partner_team_hi: "",
    village_unit: "North Unit",
    village_unit_hi: "उत्तर इकाई",
    status: "REGISTERED",
    status_label: "Registered",
    seed_number: null,
    entry_fee_amount: 100,
    effective_fee_billing_basis: "PER_ACTIVITY",
    needs_partner: false,
    is_locked_for_draw: false,
    pending_edits_count: 0,
    public_intake_responses: [
      { key: "song_lang", label: "Language", label_hi: "भाषा", value: "Hindi", value_label: "Label", value_label_hi: "नाम" },
    ],
    members: [],
    staff_fields: {
      gender: "Female",
      age: 28,
      date_of_birth: "1998-01-01",
      father_or_spouse_name: "Ramesh Verma",
      phone: "9876543210",
      district: "Jaipur",
      email: "asha@example.test",
      notes: "Secret staff note",
      custom_intake_responses: [
        { key: "id_note", label: "ID Note", label_hi: "आईडी टिप्पणी", value: "Secret", value_label: "Label", value_label_hi: "नाम", is_public: false },
      ],
      rules_declaration_accepted_at: "2026-12-21T10:00:00Z",
    },
    staff_members: [
      {
        member_id: "mem-1",
        display_name: "Asha Verma",
        display_name_hi: "आशा वर्मा",
        village_unit: "North Unit",
        village_unit_hi: "उत्तर इकाई",
        gender: "Female",
        age: 28,
        date_of_birth: "1998-01-01",
        father_or_spouse_name: "Ramesh Verma",
        phone: "9876543210",
        district: "Jaipur",
        email: "asha@example.test",
        notes: "Secret",
        custom_intake_responses: [],
        rules_declaration_accepted_at: "2026-12-21T10:00:00Z",
      },
    ],
    ...overrides,
  };
}

test("groupRowsForPublicPrint strictly strips all private fields", () => {
  const row = makeRow();
  const withdrawn = makeRow({ registration_id: "reg-w", status: "WITHDRAWN" });
  const groups = groupRowsForPublicPrint([row, withdrawn]);

  assert.equal(groups.length, 1);
  assert.equal(groups[0].total_rows, 1);
  assert.equal(groups[0].categories[0].rows.length, 1);

  const pub = groups[0].categories[0].rows[0] as unknown as Record<string, unknown>;
  assert.equal(pub.serial_no, 1);
  assert.equal(pub.player_name, "Asha Verma");
  assert.equal(pub.entry_fee_amount, 100);

  for (const forbidden of [
    "staff_fields",
    "staff_members",
    "phone",
    "email",
    "father_or_spouse_name",
    "date_of_birth",
    "age",
    "district",
    "notes",
    "custom_intake_responses",
    "rules_declaration_accepted_at",
  ]) {
    assert.equal(forbidden in pub, false, `public print row must not include ${forbidden}`);
  }
  assert.deepEqual(pub.public_intake_responses, [
    { key: "song_lang", label: "Language", label_hi: "भाषा", value: "Hindi", value_label: "Label", value_label_hi: "नाम" },
  ]);
});

test("groupRowsForStaffPrint keeps staff check-in details and filters by module/category", () => {
  const rows = [
    makeRow({ registration_id: "r1", module_id: "m1", category_id: "c1" }),
    makeRow({ registration_id: "r2", module_id: "m2", module_slug: "game-b", category_id: "c2" }),
  ];

  const filtered = groupRowsForStaffPrint(rows, { moduleFilter: "m2" });
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0].categories[0].rows[0].phone, "9876543210");
  assert.equal(filtered[0].categories[0].rows[0].entry_fee_amount, 100);
  assert.equal(filtered[0].categories[0].rows[0].father_or_spouse_name, "Ramesh Verma");
});

test("formatBilingualLabel supports en, hi, and both modes cleanly", () => {
  assert.equal(formatBilingualLabel("Game A", "खेल क", "en"), "Game A");
  assert.equal(formatBilingualLabel("Game A", "खेल क", "hi"), "खेल क");
  assert.equal(formatBilingualLabel("Game A", "खेल क", "both"), "Game A / खेल क");
  assert.equal(formatBilingualLabel("Same", "Same", "both"), "Same");
  assert.equal(formatBilingualLabel("", "खेल क", "en"), "खेल क");
});

test("formatWhatsAppVerificationNotice builds clean EN, HI, and bilingual notices", () => {
  const festival = { title: "Annual Meet", title_hi: "वार्षिक उत्सव", slug: "annual-meet" };
  const en = formatWhatsAppVerificationNotice({
    festival,
    totalEntries: 12,
    listUrl: "https://example.test/en/events/annual-meet/participants",
    mode: "en",
  });
  assert.match(en, /Annual Meet/);
  assert.match(en, /Total entries: 12/);
  assert.match(en, /https:\/\/example\.test\/en\/events\/annual-meet\/participants/);

  const hi = formatWhatsAppVerificationNotice({
    festival,
    totalEntries: 12,
    listUrl: "https://example.test/hi/events/annual-meet/participants",
    mode: "hi",
  });
  assert.match(hi, /वार्षिक उत्सव/);
  assert.match(hi, /कुल प्रविष्टियाँ: 12/);

  const both = formatWhatsAppVerificationNotice({
    festival,
    totalEntries: 12,
    listUrl: "https://example.test/hi/events/annual-meet/participants",
    registerUrl: "https://example.test/hi/events/annual-meet/register",
    mode: "both",
    deadlineLabel: "27 Dec",
  });
  assert.match(both, /वार्षिक उत्सव/);
  assert.match(both, /Annual Meet/);
  assert.match(both, /27 Dec/);
  assert.match(both, /register/);
});

test("formatCircularShareText formats numbered bilingual circulars without truncation", () => {
  const longBody = "A".repeat(1500);
  const en = formatCircularShareText({
    circularNumber: "CIRC-02",
    title: "Updated Schedule",
    text: longBody,
    locale: "en",
  });
  assert.match(en, /Circular CIRC-02 — Updated Schedule/);
  assert.ok(en.includes(longBody));

  const hi = formatCircularShareText({
    circularNumber: "CIRC-02",
    titleHi: "अद्यतन समय-सारणी",
    textHi: "पूरा विवरण",
    locale: "hi",
  });
  assert.match(hi, /परिपत्र CIRC-02 — अद्यतन समय-सारणी/);
  assert.match(hi, /पूरा विवरण/);
});

test("verificationDeadline prefers the entry deadline, then the first day, and never a past one", () => {
  const now = new Date("2026-12-21T06:00:00Z");
  const closing = verificationDeadline(
    { entries_close_at: "2026-12-25T12:30:00Z", start_date: "2026-12-27" },
    now,
  );
  assert.match(closing?.en ?? "", /25 Dec 2026/);
  assert.match(closing?.en ?? "", /6:00/);
  assert.match(closing?.hi ?? "", /दिस/);

  const firstDay = verificationDeadline(
    { entries_close_at: "2026-12-20T12:30:00Z", start_date: "2026-12-27" },
    now,
  );
  assert.equal(firstDay?.en, "27 Dec 2026");
  assert.equal(verificationDeadline({ start_date: "2026-12-21" }, now), null);
  assert.equal(verificationDeadline({ entries_close_at: null, start_date: null }, now), null);
});

test("formatWhatsAppVerificationNotice writes the deadline in each language", () => {
  const text = formatWhatsAppVerificationNotice({
    festival: { title: "Sample Event", title_hi: "नमूना आयोजन", slug: "sample" },
    totalEntries: 2,
    listUrl: "https://example.test/list",
    mode: "both",
    deadlineLabel: "27 Dec 2026",
    deadlineLabelHi: "27 दिस॰ 2026",
  });
  assert.match(text, /Please verify before: 27 Dec 2026/);
  assert.match(text, /जाँच लें: 27 दिस॰ 2026/);
});

test("person numbers are shown for one person or a pair, not as a long row for a team", () => {
  const of = (...n: string[]) => ({ members: n.map((person_number) => ({ person_number })) });
  assert.equal(personNumbers(of("P-0001")), "P-0001");
  assert.equal(personNumbers(of("P-0001", "")), "P-0001");
  assert.equal(personNumbers(of("P-0001", "P-0002")), "P-0001, P-0002");
  assert.equal(personNumbers(of("P-0001", "P-0002", "P-0003")), "");
  assert.equal(personNumbers({}), "");
});
