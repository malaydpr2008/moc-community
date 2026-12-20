import assert from "node:assert/strict";
import test from "node:test";

import {
  formatScheduleClock,
  projectScheduleClient,
  type ScheduleBreakInput,
  type ScheduleTrackInput,
} from "./schedule.ts";

test("projectScheduleClient returns null projections for unstarted tracks", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 15,
      state: "NOT_STARTED",
      anchor_started_at: null,
      active_offset_minutes: 0,
      blocks: [
        { id: "b1", title: "Block 1", order_index: 0, duration_minutes: 15, state: "QUEUED" },
      ],
    },
  ];
  const out = projectScheduleClient(tracks, [], "2027-01-02T04:00:00.000Z");
  assert.equal(out.active_break, null);
  assert.equal(out.tracks[0].blocks[0].projected_start_at, null);
  assert.equal(out.tracks[0].blocks[0].projected_end_at, null);
});

test("projectScheduleClient handles late start, early completion, and independent parallel track shifts", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T04:15:00.000Z",
      active_offset_minutes: 10,
      display_order: 0,
      blocks: [
        {
          id: "t1-b1",
          title: "Round 1",
          order_index: 0,
          duration_minutes: 20,
          state: "COMPLETED",
          actual_started_at: "2027-01-02T04:15:00.000Z",
          actual_ended_at: "2027-01-02T04:30:00.000Z",
        },
        {
          id: "t1-b2",
          title: "Round 2",
          order_index: 1,
          duration_minutes: 15,
          state: "QUEUED",
        },
      ],
    },
    {
      id: "t2",
      title: "Track 2",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T04:15:00.000Z",
      active_offset_minutes: 0,
      display_order: 1,
      blocks: [
        {
          id: "t2-b1",
          title: "Session 1",
          order_index: 0,
          duration_minutes: 25,
          state: "QUEUED",
        },
      ],
    },
  ];

  const out = projectScheduleClient(tracks, [], "2027-01-02T04:32:00.000Z");
  // Track 1 block 2 starts at early end 04:30 + 10 min shift = 04:40, ends at 04:55.
  assert.equal(out.tracks[0].blocks[1].projected_start_at, "2027-01-02T04:40:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_end_at, "2027-01-02T04:55:00.000Z");
  // Track 2 is completely unaffected by Track 1's shift or early end.
  assert.equal(out.tracks[1].blocks[0].projected_start_at, "2027-01-02T04:15:00.000Z");
  assert.equal(out.tracks[1].blocks[0].projected_end_at, "2027-01-02T04:40:00.000Z");
});

test("projectScheduleClient applies planned, active, and resumed shared Lunch Break across tracks", () => {
  const baseTracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 30,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 0,
      blocks: [
        { id: "m1", title: "Morning", order_index: 0, duration_minutes: 30, state: "QUEUED" },
        {
          id: "a1",
          title: "Afternoon 1",
          order_index: 1,
          duration_minutes: 20,
          state: "QUEUED",
          after_break_id: "lunch",
        },
        { id: "a2", title: "Afternoon 2", order_index: 2, duration_minutes: 20, state: "QUEUED" },
      ],
    },
  ];

  // Planned 60-min break adds 60 min after 06:30 -> 07:30.
  const planned: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "PLANNED",
    },
  ];
  const rPlanned = projectScheduleClient(baseTracks, planned, "2027-01-02T06:00:00.000Z");
  assert.equal(rPlanned.active_break, null);
  assert.equal(rPlanned.tracks[0].blocks[1].projected_start_at, "2027-01-02T07:30:00.000Z");
  assert.equal(rPlanned.tracks[0].blocks[2].projected_start_at, "2027-01-02T07:50:00.000Z");

  // Active break running overtime pushes afternoon past now.
  const active: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "ACTIVE",
      actual_started_at: "2027-01-02T06:30:00.000Z",
    },
  ];
  const rActive = projectScheduleClient(baseTracks, active, "2027-01-02T07:45:00.000Z");
  assert.equal(rActive.active_break?.id, "lunch");
  assert.equal(rActive.tracks[0].blocks[1].projected_start_at, "2027-01-02T07:45:00.000Z");
  assert.equal(rActive.tracks[0].blocks[2].projected_start_at, "2027-01-02T08:05:00.000Z");

  // Resumed break uses max(cursor, actual_resumed_at).
  const resumed: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "RESUMED",
      actual_started_at: "2027-01-02T06:30:00.000Z",
      actual_resumed_at: "2027-01-02T07:20:00.000Z",
    },
  ];
  const rResumed = projectScheduleClient(baseTracks, resumed, "2027-01-02T07:20:00.000Z");
  assert.equal(rResumed.active_break, null);
  assert.equal(rResumed.tracks[0].blocks[1].projected_start_at, "2027-01-02T07:20:00.000Z");
  assert.equal(rResumed.tracks[0].blocks[2].projected_start_at, "2027-01-02T07:40:00.000Z");
});

test("projectScheduleClient pauses fallback tracks without after_break_id when day break is ACTIVE", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 15,
      state: "PAUSED_BREAK",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 0,
      blocks: [
        { id: "b1", title: "Next", order_index: 0, duration_minutes: 15, state: "QUEUED" },
      ],
    },
  ];
  const breaks: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "ACTIVE",
      actual_started_at: "2027-01-02T06:30:00.000Z",
    },
  ];
  const out = projectScheduleClient(tracks, breaks, "2027-01-02T06:40:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_start_at, "2027-01-02T07:30:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_end_at, "2027-01-02T07:45:00.000Z");
});

test("projectScheduleClient mirrors day_resumed_break fallback picking the latest resumed break", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 0,
      blocks: [
        { id: "b1", title: "Next", order_index: 0, duration_minutes: 20, state: "QUEUED" },
      ],
    },
    {
      id: "t-unstarted",
      title: "Track Unstarted",
      day_number: 1,
      default_item_minutes: 20,
      state: "NOT_STARTED",
      anchor_started_at: null,
      active_offset_minutes: 0,
      blocks: [
        { id: "u1", title: "Waiting", order_index: 0, duration_minutes: 20, state: "QUEUED" },
      ],
    },
  ];
  const breaks: ScheduleBreakInput[] = [
    {
      id: "tea",
      day_number: 1,
      title: "Tea Break",
      planned_duration_minutes: 15,
      state: "RESUMED",
      actual_resumed_at: "2027-01-02T06:45:00.000Z",
      display_order: 0,
    },
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "RESUMED",
      actual_resumed_at: "2027-01-02T08:10:00.000Z",
      display_order: 1,
    },
  ];
  const out = projectScheduleClient(tracks, breaks, "2027-01-02T08:15:00.000Z");
  // Started track uses latest resumed break (08:10).
  assert.equal(out.tracks[0].blocks[0].projected_start_at, "2027-01-02T08:10:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_end_at, "2027-01-02T08:30:00.000Z");
  // Unstarted track (cursor === null) does not get fallback break times fabricated.
  assert.equal(out.tracks[1].blocks[0].projected_start_at, null);
  assert.equal(out.tracks[1].blocks[0].projected_end_at, null);
});

test("projectScheduleClient uses max() for RESUMED breaks instead of overwriting a later cursor", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 0,
      blocks: [
        {
          id: "m1",
          title: "Overrun",
          order_index: 0,
          duration_minutes: 95,
          state: "QUEUED",
        },
        {
          id: "a1",
          title: "Afternoon",
          order_index: 1,
          duration_minutes: 20,
          state: "QUEUED",
          after_break_id: "lunch",
        },
      ],
    },
  ];
  const breaks: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "RESUMED",
      actual_resumed_at: "2027-01-02T07:20:00.000Z",
    },
  ];
  // m1 ends at 07:35, later than actual_resumed_at 07:20 -> a1 stays at 07:35.
  const out = projectScheduleClient(tracks, breaks, "2027-01-02T07:25:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_start_at, "2027-01-02T07:35:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_end_at, "2027-01-02T07:55:00.000Z");
});

test("projectScheduleClient resolves planned_start_time in Asia/Kolkata with festivalStartDate", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Day 1",
      day_number: 1,
      default_item_minutes: 30,
      state: "NOT_STARTED",
      planned_start_time: "09:30:00",
      anchor_started_at: null,
      active_offset_minutes: 0,
      blocks: [
        { id: "b1", title: "Opening", order_index: 0, duration_minutes: 30, state: "QUEUED" },
      ],
    },
    {
      id: "t2",
      title: "Day 2",
      day_number: 2,
      default_item_minutes: 30,
      state: "NOT_STARTED",
      planned_start_time: "10:00",
      anchor_started_at: null,
      active_offset_minutes: 0,
      blocks: [
        { id: "b2", title: "Finals", order_index: 0, duration_minutes: 45, state: "QUEUED" },
      ],
    },
  ];
  const out = projectScheduleClient(tracks, [], "2027-01-02T03:00:00.000Z", {
    festivalStartDate: "2027-01-02",
  });
  // 09:30 IST = 04:00 UTC; Day 2 10:00 IST = 2027-01-03T04:30 UTC.
  assert.equal(out.tracks[0].blocks[0].projected_start_at, "2027-01-02T04:00:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_end_at, "2027-01-02T04:30:00.000Z");
  assert.equal(out.tracks[1].blocks[0].projected_start_at, "2027-01-03T04:30:00.000Z");
  assert.equal(out.tracks[1].blocks[0].projected_end_at, "2027-01-03T05:15:00.000Z");

  // Without festivalStartDate, HH:MM:SS planned_start_time stays null (matches server).
  const noDate = projectScheduleClient(tracks, [], "2027-01-02T03:00:00.000Z");
  assert.equal(noDate.tracks[0].blocks[0].projected_start_at, null);
});

test("projectScheduleClient keeps IN_PROGRESS end unfloored, defers offset when actual_started_at is set, and guards fallback breaks from IN_PROGRESS", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 10,
      blocks: [
        {
          id: "live",
          title: "Live Match",
          order_index: 0,
          duration_minutes: 20,
          state: "IN_PROGRESS",
          actual_started_at: "2027-01-02T06:05:00.000Z",
        },
        {
          id: "next",
          title: "Queued Match",
          order_index: 1,
          duration_minutes: 15,
          state: "QUEUED",
        },
      ],
    },
  ];
  const breaks: ScheduleBreakInput[] = [
    {
      id: "lunch",
      day_number: 1,
      title: "Lunch Break",
      planned_duration_minutes: 60,
      state: "ACTIVE",
      actual_started_at: "2027-01-02T06:15:00.000Z",
    },
  ];

  // now is 06:50 (> 06:25), yet IN_PROGRESS end stays 06:05 + 20m = 06:25 (no nowMs floor).
  // Fallback break applies to QUEUED block (max(06:25, 07:15) = 07:15) + deferred 10m offset = 07:25.
  const out = projectScheduleClient(tracks, breaks, "2027-01-02T06:50:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_start_at, "2027-01-02T06:05:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_end_at, "2027-01-02T06:25:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_start_at, "2027-01-02T07:25:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_end_at, "2027-01-02T07:40:00.000Z");
});

test("projectScheduleClient preserves SKIPPED actual timestamps without advancing cursor", () => {
  const tracks: ScheduleTrackInput[] = [
    {
      id: "t1",
      title: "Track 1",
      day_number: 1,
      default_item_minutes: 20,
      state: "RUNNING",
      anchor_started_at: "2027-01-02T06:00:00.000Z",
      active_offset_minutes: 0,
      blocks: [
        {
          id: "s1",
          title: "Skipped with no stamps",
          order_index: 0,
          duration_minutes: 20,
          state: "SKIPPED",
        },
        {
          id: "s2",
          title: "Skipped with stamps",
          order_index: 1,
          duration_minutes: 20,
          state: "SKIPPED",
          actual_started_at: "2027-01-02T05:50:00.000Z",
          actual_ended_at: "2027-01-02T05:55:00.000Z",
        },
        {
          id: "q1",
          title: "Next queued",
          order_index: 2,
          duration_minutes: 15,
          state: "QUEUED",
        },
      ],
    },
  ];
  const out = projectScheduleClient(tracks, [], "2027-01-02T06:00:00.000Z");
  assert.equal(out.tracks[0].blocks[0].projected_start_at, null);
  assert.equal(out.tracks[0].blocks[0].projected_end_at, null);
  assert.equal(out.tracks[0].blocks[1].projected_start_at, "2027-01-02T05:50:00.000Z");
  assert.equal(out.tracks[0].blocks[1].projected_end_at, "2027-01-02T05:55:00.000Z");
  // Queued block still starts at track anchor 06:00.
  assert.equal(out.tracks[0].blocks[2].projected_start_at, "2027-01-02T06:00:00.000Z");
  assert.equal(out.tracks[0].blocks[2].projected_end_at, "2027-01-02T06:15:00.000Z");
});

test("formatScheduleClock returns empty string for missing values and formatted time otherwise", () => {
  assert.equal(formatScheduleClock(null), "");
  assert.equal(formatScheduleClock("not-a-date"), "");
  assert.ok(formatScheduleClock("2027-01-02T04:15:00.000Z", "en").length > 0);
});
