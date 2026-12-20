import {
  apiFetch,
  type SyncPullResponse,
  type SyncPushResponse,
} from "@moc-community/api-client";

import {
  localDb,
  type LocalCategoryRecord,
  type LocalFestivalRecord,
  type LocalJudgeScoreRecord,
  type LocalLineupRecord,
  type LocalMatchRecord,
  type LocalMemberRecord,
  type LocalModuleRecord,
  type LocalOutboxItem,
  type LocalPerformanceRecord,
  type LocalRegistrationRecord,
  type LocalRegistrationRequestRecord,
  type LocalScheduleBlockRecord,
  type LocalScheduleBreakRecord,
  type LocalScheduleTrackRecord,
} from "./db";

let inFlightSync: Promise<SyncRunOutcome> | null = null;

export interface SyncRunOutcome {
  authExpired: boolean;
  pushed: number;
  pulled: boolean;
  openConflictsCount: number;
  lastSyncedAt: string | null;
}

export function generateUuidV4(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export async function getMeta<T>(key: string, fallback: T): Promise<T> {
  try {
    const row = await localDb.sync_meta.get(key);
    return row ? (row.value as T) : fallback;
  } catch {
    return fallback;
  }
}

export async function setMeta(key: string, value: unknown): Promise<void> {
  try {
    await localDb.sync_meta.put({ key, value });
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export async function enqueueMemberMutation(params: {
  entityId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord: LocalMemberRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "MemberProfile",
    entity_id: params.entityId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.members, localDb.sync_outbox, async () => {
    await localDb.members.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });

  return item;
}

export async function enqueueMatchMutation(params: {
  entityId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord: LocalMatchRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "Match",
    entity_id: params.entityId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.matches, localDb.sync_outbox, async () => {
    await localDb.matches.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });

  return item;
}

export async function enqueueRegistrationMutation(params: {
  entityId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord: LocalRegistrationRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "EventRegistration",
    entity_id: params.entityId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.registrations, localDb.sync_outbox, async () => {
    await localDb.registrations.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });

  return item;
}

/** Spec 024: queue an offline Festival lifecycle or participation-cap update. */
export async function enqueueFestivalUpdate(params: {
  festivalId: string;
  baseVersion: number;
  payload: Partial<{
    status: string;
    is_published: boolean;
    public_intake_open: boolean;
    max_sports_per_person: number | null;
    max_cultural_per_person: number | null;
  }>;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const cleanPayload: Record<string, unknown> = {};
  const fieldTimestamps: Record<string, string> = {};
  for (const [key, value] of Object.entries(params.payload)) {
    if (value !== undefined) {
      cleanPayload[key] = value;
      fieldTimestamps[key] = nowIso;
    }
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "Festival",
    entity_id: params.festivalId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: cleanPayload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.festivals, localDb.sync_outbox, async () => {
    const existing = await localDb.festivals.get(params.festivalId);
    if (existing) {
      await localDb.festivals.put({
        ...existing,
        ...(params.payload as Partial<LocalFestivalRecord>),
        updated_at: nowIso,
      });
    }
    await localDb.sync_outbox.put(item);
  });

  return item;
}

/** Spec 024 (Wave 2): queue an offline ActivityModule live_status update. */
export async function enqueueModuleLiveStatus(params: {
  moduleId: string;
  baseVersion: number;
  liveStatus: "UPCOMING" | "LIVE" | "COMPLETED";
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const payload: Record<string, unknown> = { live_status: params.liveStatus };
  const fieldTimestamps: Record<string, string> = { live_status: nowIso };
  if (params.liveStatus === "LIVE") {
    payload.live_started_at = nowIso;
    fieldTimestamps.live_started_at = nowIso;
  } else if (params.liveStatus === "COMPLETED") {
    payload.live_ended_at = nowIso;
    fieldTimestamps.live_ended_at = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "ActivityModule",
    entity_id: params.moduleId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.modules, localDb.sync_outbox, async () => {
    const existing = await localDb.modules.get(params.moduleId);
    if (existing) {
      await localDb.modules.put({
        ...existing,
        live_status: params.liveStatus,
        ...(params.liveStatus === "LIVE" ? { live_started_at: nowIso } : {}),
        ...(params.liveStatus === "COMPLETED" ? { live_ended_at: nowIso } : {}),
        updated_at: nowIso,
      });
    }
    await localDb.sync_outbox.put(item);
  });

  return item;
}

/** Spec 024 (Wave 2): queue an offline ScheduleTrack create/update. */
export async function enqueueScheduleTrackUpdate(params: {
  trackId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord?: LocalScheduleTrackRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "ScheduleTrack",
    entity_id: params.trackId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.schedule_tracks, localDb.sync_outbox, async () => {
    if (params.localRecord) {
      await localDb.schedule_tracks.put({
        ...params.localRecord,
        ...(params.payload as Partial<LocalScheduleTrackRecord>),
        updated_at: nowIso,
      });
    } else {
      const existing = await localDb.schedule_tracks.get(params.trackId);
      if (existing) {
        await localDb.schedule_tracks.put({
          ...existing,
          ...(params.payload as Partial<LocalScheduleTrackRecord>),
          updated_at: nowIso,
        });
      }
    }
    await localDb.sync_outbox.put(item);
  });

  return item;
}

/** Spec 024 (Wave 2): queue an offline ScheduleBlock create/update. */
export async function enqueueScheduleBlockUpdate(params: {
  blockId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord?: LocalScheduleBlockRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "ScheduleBlock",
    entity_id: params.blockId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.schedule_blocks, localDb.sync_outbox, async () => {
    if (params.localRecord) {
      await localDb.schedule_blocks.put({
        ...params.localRecord,
        ...(params.payload as Partial<LocalScheduleBlockRecord>),
        updated_at: nowIso,
      });
    } else {
      const existing = await localDb.schedule_blocks.get(params.blockId);
      if (existing) {
        await localDb.schedule_blocks.put({
          ...existing,
          ...(params.payload as Partial<LocalScheduleBlockRecord>),
          updated_at: nowIso,
        });
      }
    }
    await localDb.sync_outbox.put(item);
  });

  return item;
}

/** Spec 024 (Wave 2): queue an offline ScheduleBreak create/update. */
export async function enqueueScheduleBreakUpdate(params: {
  breakId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord?: LocalScheduleBreakRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "ScheduleBreak",
    entity_id: params.breakId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.schedule_breaks, localDb.sync_outbox, async () => {
    if (params.localRecord) {
      await localDb.schedule_breaks.put({
        ...params.localRecord,
        ...(params.payload as Partial<LocalScheduleBreakRecord>),
        updated_at: nowIso,
      });
    } else {
      const existing = await localDb.schedule_breaks.get(params.breakId);
      if (existing) {
        await localDb.schedule_breaks.put({
          ...existing,
          ...(params.payload as Partial<LocalScheduleBreakRecord>),
          updated_at: nowIso,
        });
      }
    }
    await localDb.sync_outbox.put(item);
  });

  return item;
}

export async function enqueuePerformanceMutation(params: {
  entryId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord: LocalPerformanceRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "PerformanceEntry",
    entity_id: params.entryId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.performances, localDb.sync_outbox, async () => {
    await localDb.performances.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });

  return item;
}

export async function enqueueJudgeScoreMutation(params: {
  scoreId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord: LocalJudgeScoreRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "JudgeScore",
    entity_id: params.scoreId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction("rw", localDb.judge_scores, localDb.sync_outbox, async () => {
    await localDb.judge_scores.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });

  return item;
}

async function getUnsyncedFieldsByEntity(): Promise<Map<string, Set<string>>> {
  const items = await localDb.sync_outbox.where("status").anyOf("QUEUED", "RETRYING").toArray();
  const map = new Map<string, Set<string>>();
  for (const item of items) {
    const key = `${item.entity_type}:${item.entity_id}`;
    if (!map.has(key)) map.set(key, new Set());
    const set = map.get(key)!;
    for (const field of Object.keys(item.payload)) {
      set.add(field);
    }
  }
  return map;
}

/** Spec 017: save a side's XI on this phone and queue it (match_id and side always travel along). */
export async function enqueueLineupMutation(params: {
  record: LocalLineupRecord;
  changed: Array<"players" | "captain" | "keeper">;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const { record } = params;
  const payload: Record<string, unknown> = { match_id: record.match_id, side: record.side };
  const fieldTimestamps: Record<string, string> = {};
  for (const key of params.changed) {
    payload[key] = record[key];
    fieldTimestamps[key] = nowIso;
  }
  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "MatchLineup",
    entity_id: record.id,
    operation: "UPSERT",
    base_version: record.version ?? 0,
    payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };
  await localDb.transaction("rw", localDb.lineups, localDb.sync_outbox, async () => {
    await localDb.lineups.put({ ...record, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });
  return item;
}

async function getRejectedRequestErrors(): Promise<Map<string, string>> {
  const rejected = await localDb.sync_outbox.where("status").equals("REJECTED").toArray();
  const map = new Map<string, string>();
  for (const item of rejected) {
    if (item.entity_type === "RegistrationRequest") {
      map.set(item.entity_id, item.error_message || "Rejected");
    }
  }
  return map;
}

/** Spec 023: queue an offline staff review action without fabricating server-created record IDs. */
export async function enqueueRequestAction(params: {
  requestId: string;
  baseVersion: number;
  action: "approve" | "merge" | "apply_correction" | "reject" | "undo";
  payload: Record<string, unknown>;
  optimisticStatus?: LocalRegistrationRequestRecord["status"];
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fullPayload = { ...params.payload, action: params.action };
  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "RegistrationRequest",
    entity_id: params.requestId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: fullPayload,
    field_timestamps: { status: nowIso },
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };
  await localDb.transaction(
    "rw",
    localDb.registration_requests,
    localDb.sync_outbox,
    async () => {
      const existing = await localDb.registration_requests.get(params.requestId);
      if (existing) {
        await localDb.registration_requests.put({
          ...existing,
          previous_status: existing.previous_status ?? existing.status,
          status: params.optimisticStatus ?? existing.status,
          sync_pending: true,
          sync_error: undefined,
          updated_at: nowIso,
        });
      }
      await localDb.sync_outbox.put(item);
    },
  );
  return item;
}

/** Fields of a side's XI still waiting to sync, by `${match_id}:${side}`. */
async function getUnsyncedLineupFields(): Promise<Map<string, Set<string>>> {
  const items = await localDb.sync_outbox.where("status").anyOf("QUEUED", "RETRYING").toArray();
  const map = new Map<string, Set<string>>();
  for (const item of items) {
    if (item.entity_type !== "MatchLineup") continue;
    const key = `${item.payload.match_id}:${item.payload.side}`;
    const set = map.get(key) ?? new Set<string>();
    for (const field of Object.keys(item.payload)) if (field !== "match_id" && field !== "side") set.add(field);
    map.set(key, set);
  }
  return map;
}

export async function pullDeltaFromServer(): Promise<{
  ok: boolean;
  authExpired: boolean;
  openConflictsCount: number;
  lastSyncedAt: string | null;
}> {
  const since = await getMeta<string | null>("last_pull_cursor", null);
  const url = since
    ? `/api/v1/sync/pull/?since=${encodeURIComponent(since)}`
    : "/api/v1/sync/pull/";

  const res = await apiFetch<SyncPullResponse>(url);
  if (res.status === 401 || res.status === 403) {
    return { ok: false, authExpired: true, openConflictsCount: 0, lastSyncedAt: null };
  }
  if (!res.ok || !res.data) {
    return {
      ok: false,
      authExpired: false,
      openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
      lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
    };
  }

  const data = res.data;
  const unsyncedFields = await getUnsyncedFieldsByEntity();
  const unsyncedLineups = await getUnsyncedLineupFields();
  const rejectedRequestErrors = await getRejectedRequestErrors();

  await localDb.transaction(
    "rw",
    [
      localDb.members,
      localDb.festivals,
      localDb.modules,
      localDb.categories,
      localDb.registrations,
      localDb.matches,
      localDb.performances,
      localDb.judge_scores,
      localDb.lineups,
      localDb.registration_requests,
      localDb.schedule_tracks,
      localDb.schedule_blocks,
      localDb.schedule_breaks,
      localDb.sync_meta,
    ],
    async () => {
      const upsertSafe = async (rec: Record<string, unknown>, scope: "self" | "directory" | "guest") => {
        const id = String(rec.id || "");
        if (!id) return;
        const existing = await localDb.members.get(id);
        const protectedFields = unsyncedFields.get(`MemberProfile:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...rec, scope };
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) {
              merged[f] = (existing as unknown as Record<string, unknown>)[f];
            }
          }
        }
        await localDb.members.put(merged as unknown as LocalMemberRecord);
      };

      if (data.self_profile) {
        await upsertSafe(data.self_profile, "self");
      }
      for (const dm of data.directory_members || []) {
        await upsertSafe(dm, "directory");
      }
      for (const g of data.guests || []) {
        // Spec 010: a card deleted on another phone leaves this one too.
        if ((g as { deleted_at?: string | null }).deleted_at) {
          if (g.id) await localDb.members.delete(String(g.id));
          continue;
        }
        await upsertSafe(g, "guest");
      }

      for (const f of data.festivals || []) {
        const id = String(f.id || "");
        if (!id) continue;
        const existing = await localDb.festivals.get(id);
        const protectedFields = unsyncedFields.get(`Festival:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...f };
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        await localDb.festivals.put(merged as unknown as LocalFestivalRecord);
      }
      for (const m of data.modules || []) {
        const id = String(m.id || "");
        if (!id) continue;
        const existing = await localDb.modules.get(id);
        const protectedFields = unsyncedFields.get(`ActivityModule:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...m };
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        await localDb.modules.put(merged as unknown as LocalModuleRecord);
      }
      for (const c of data.categories || []) {
        if (c.id) await localDb.categories.put(c as unknown as LocalCategoryRecord);
      }
      for (const r of data.registrations || []) {
        const id = String(r.id || "");
        if (!id) continue;
        const existing = await localDb.registrations.get(id);
        const protectedFields = unsyncedFields.get(`EventRegistration:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...r };
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) merged[f] = (existing as unknown as Record<string, unknown>)[f];
          }
        }
        await localDb.registrations.put(merged as unknown as LocalRegistrationRecord);
      }
      for (const mt of data.matches || []) {
        const id = String(mt.id || "");
        if (!id) continue;
        const existing = await localDb.matches.get(id);
        const protectedFields = unsyncedFields.get(`Match:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...mt };
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) merged[f] = (existing as unknown as Record<string, unknown>)[f];
          }
        }
        await localDb.matches.put(merged as unknown as LocalMatchRecord);
      }
      for (const perf of data.performances || []) {
        const id = String(perf.id || "");
        if (!id) continue;
        const existing = await localDb.performances.get(id);
        const protectedFields = unsyncedFields.get(`PerformanceEntry:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...perf };
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) merged[f] = (existing as unknown as Record<string, unknown>)[f];
          }
        }
        await localDb.performances.put(merged as unknown as LocalPerformanceRecord);
      }
      for (const js of data.judge_scores || []) {
        const id = String(js.id || "");
        if (!id) continue;
        const existing = await localDb.judge_scores.get(id);
        const protectedFields = unsyncedFields.get(`JudgeScore:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...js };
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) merged[f] = (existing as unknown as Record<string, unknown>)[f];
          }
        }
        await localDb.judge_scores.put(merged as unknown as LocalJudgeScoreRecord);
      }

      for (const raw of (data as { lineups?: Array<Record<string, unknown>> }).lineups || []) {
        const key = `${raw.match_id}:${raw.side}`;
        const existing = await localDb.lineups.get(key);
        const merged: Record<string, unknown> = { ...(existing || {}), ...raw, key };
        const protectedFields = unsyncedLineups.get(key);
        if (existing && protectedFields) {
          for (const f of protectedFields) merged[f] = (existing as unknown as Record<string, unknown>)[f];
        }
        await localDb.lineups.put(merged as unknown as LocalLineupRecord);
      }

      const incomingRequests =
        (data as { registration_requests?: Array<Record<string, unknown>> })
          .registration_requests || [];
      for (const rr of incomingRequests) {
        const id = String(rr.id ?? "");
        if (!id) continue;
        const hasPending = unsyncedFields.has(`RegistrationRequest:${id}`);
        if (hasPending) continue;
        await localDb.registration_requests.put({
          ...(rr as unknown as LocalRegistrationRequestRecord),
          sync_pending: false,
          sync_error: rejectedRequestErrors.get(id),
          previous_status: undefined,
        });
      }

      for (const tr of data.schedule_tracks || []) {
        const id = String(tr.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_tracks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleTrack:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...tr };
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        await localDb.schedule_tracks.put(merged as unknown as LocalScheduleTrackRecord);
      }

      for (const bl of data.schedule_blocks || []) {
        const id = String(bl.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_blocks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleBlock:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...bl };
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        await localDb.schedule_blocks.put(merged as unknown as LocalScheduleBlockRecord);
      }

      for (const br of data.schedule_breaks || []) {
        const id = String(br.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_breaks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleBreak:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...br };
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        await localDb.schedule_breaks.put(merged as unknown as LocalScheduleBreakRecord);
      }

      await localDb.sync_meta.put({ key: "last_pull_cursor", value: data.next_cursor });
      await localDb.sync_meta.put({ key: "last_synced_at", value: data.next_cursor });
      await localDb.sync_meta.put({
        key: "open_conflicts_count",
        value: data.open_conflicts_count,
      });
    },
  );

  return {
    ok: true,
    authExpired: false,
    openConflictsCount: data.open_conflicts_count,
    lastSyncedAt: data.next_cursor,
  };
}

async function _executeSyncNow(): Promise<SyncRunOutcome> {
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    return {
      authExpired: false,
      pushed: 0,
      pulled: false,
      openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
      lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
    };
  }

  let pushed = 0;

  while (true) {
    const pending = await localDb.sync_outbox
      .where("status")
      .anyOf("QUEUED", "RETRYING")
      .sortBy("created_at");

    if (pending.length === 0) break;

    const batch = pending.slice(0, 50);
    const res = await apiFetch<SyncPushResponse>("/api/v1/sync/push/", {
      method: "POST",
      body: JSON.stringify({
        mutations: batch.map((m) => ({
          mutation_id: m.mutation_id,
          entity_type: m.entity_type,
          entity_id: m.entity_id,
          operation: m.operation,
          base_version: m.base_version,
          payload: m.payload,
          field_timestamps: m.field_timestamps,
        })),
      }),
    });

    if (res.status === 401 || res.status === 403) {
      // Preserve 100% of sync_outbox intact and surface re-login prompt
      return {
        authExpired: true,
        pushed,
        pulled: false,
        openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
        lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
      };
    }

    if (!res.ok || !res.data) {
      for (const item of batch) {
        await localDb.sync_outbox.update(item.mutation_id, {
          status: "RETRYING",
          retry_count: item.retry_count + 1,
          error_message: res.error || "Network error",
        });
      }
      return {
        authExpired: false,
        pushed,
        pulled: false,
        openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
        lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
      };
    }

    for (const r of res.data.results) {
      const sent = batch.find((b) => b.mutation_id === r.mutation_id);
      if (
        r.status === "APPLIED" ||
        r.status === "ALREADY_APPLIED" ||
        r.status === "MERGED_WITH_CONFLICT"
      ) {
        await localDb.sync_outbox.delete(r.mutation_id);
        if (sent?.entity_type === "RegistrationRequest") {
          const existingReq = await localDb.registration_requests.get(sent.entity_id);
          if (existingReq) {
            await localDb.registration_requests.update(sent.entity_id, {
              sync_pending: false,
              sync_error: undefined,
              previous_status: undefined,
            });
          }
        }
        pushed += 1;
      } else {
        await localDb.sync_outbox.update(r.mutation_id, {
          status: "REJECTED",
          error_message: r.detail || r.status,
        });
        if (sent?.entity_type === "RegistrationRequest") {
          const existingReq = await localDb.registration_requests.get(sent.entity_id);
          if (existingReq) {
            await localDb.registration_requests.update(sent.entity_id, {
              sync_pending: false,
              sync_error: r.detail || r.status,
              ...(existingReq.previous_status
                ? { status: existingReq.previous_status, previous_status: undefined }
                : {}),
            });
          }
        }
      }
    }

    if (batch.length < 50) break;
  }

  const pull = await pullDeltaFromServer();
  return {
    authExpired: pull.authExpired,
    pushed,
    pulled: pull.ok,
    openConflictsCount: pull.openConflictsCount,
    lastSyncedAt: pull.lastSyncedAt,
  };
}

export function runSyncNow(): Promise<SyncRunOutcome> {
  if (!inFlightSync) {
    inFlightSync = _executeSyncNow().finally(() => {
      inFlightSync = null;
    });
  }
  return inFlightSync;
}

export async function dismissRejectedMutation(mutationId: string): Promise<void> {
  const item = await localDb.sync_outbox.get(mutationId);
  await localDb.sync_outbox.delete(mutationId);
  if (item?.entity_type === "RegistrationRequest") {
    await localDb.registration_requests.update(item.entity_id, { sync_error: undefined });
  }
}

export async function retryRejectedMutation(mutationId: string): Promise<void> {
  const item = await localDb.sync_outbox.get(mutationId);
  await localDb.sync_outbox.update(mutationId, {
    status: "QUEUED",
    error_message: undefined,
    retry_count: 0,
  });
  if (item?.entity_type === "RegistrationRequest") {
    await localDb.registration_requests.update(item.entity_id, {
      sync_error: undefined,
      sync_pending: true,
    });
  }
}

export async function clearOfflineCacheSafely(): Promise<{ cleared: boolean; reason?: string }> {
  const pendingCount = await localDb.sync_outbox
    .where("status")
    .anyOf("QUEUED", "RETRYING")
    .count();
  if (pendingCount > 0) {
    return { cleared: false, reason: "PENDING_EDITS_EXIST" };
  }
  await localDb.members.clear();
  await localDb.sync_meta.delete("last_pull_cursor");
  return { cleared: true };
}
