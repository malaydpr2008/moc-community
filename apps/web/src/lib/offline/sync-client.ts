import {
  apiFetch,
  type SyncPullResponse,
  type SyncPushResponse,
} from "@moc-community/api-client";

import {
  localDb,
  type LocalCategoryPodiumPlaceRecord,
  type LocalCategoryPodiumRecord,
  type LocalCategoryRecord,
  type LocalDirectPodiumHeatRecord,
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
import { withLocalBalls } from "../balls";
import { savedKeysToDrop } from "../saved-copies";
import { ENTRY_PLAYER, pushOrder, withWaitingPlayers } from "../entry-players";

let inFlightSync: Promise<SyncRunOutcome> | null = null;
let inFlightPush: Promise<SyncRunOutcome> | null = null;

export interface SyncRejectedItem {
  mutation_id: string;
  entity_type: string;
  entity_id: string;
  status: string;
  error_code: string;
  detail: string;
}

export interface SyncRunOutcome {
  authExpired: boolean;
  pushed: number;
  pulled: boolean;
  openConflictsCount: number;
  lastSyncedAt: string | null;
  rejected: SyncRejectedItem[];
}

type OutboxSnapshot =
  | { existed: true; record: Record<string, unknown> }
  | { existed: false };

const SYNC_ERROR_ENTITY_TYPES = new Set([
  "Festival",
  "ActivityModule",
  "ScheduleTrack",
  "ScheduleBlock",
  "ScheduleBreak",
  "DirectPodiumHeat",
  "CategoryPodium",
]);

function outboxPrevKey(mutationId: string): string {
  return `outbox_prev:${mutationId}`;
}

async function saveOutboxSnapshot(mutationId: string, existing: unknown): Promise<void> {
  const snapshot: OutboxSnapshot = existing
    ? { existed: true, record: existing as Record<string, unknown> }
    : { existed: false };
  await localDb.sync_meta.put({ key: outboxPrevKey(mutationId), value: snapshot });
}

function getEntityTableAndKey(
  entityType: string,
  entityId: string,
  payload?: Record<string, unknown>,
): { tableName: string; key: string } | null {
  switch (entityType) {
    case "MemberProfile":
      return { tableName: "members", key: entityId };
    case "Festival":
      return { tableName: "festivals", key: entityId };
    case "ActivityModule":
      return { tableName: "modules", key: entityId };
    case "EventRegistration":
      return { tableName: "registrations", key: entityId };
    case "Match":
      return { tableName: "matches", key: entityId };
    case "PerformanceEntry":
      return { tableName: "performances", key: entityId };
    case "JudgeScore":
      return { tableName: "judge_scores", key: entityId };
    case "MatchLineup": {
      const matchId = payload?.match_id;
      const side = payload?.side;
      const key =
        matchId && side ? `${String(matchId)}:${String(side)}` : entityId;
      return { tableName: "lineups", key };
    }
    case "ScheduleTrack":
      return { tableName: "schedule_tracks", key: entityId };
    case "ScheduleBlock":
      return { tableName: "schedule_blocks", key: entityId };
    case "ScheduleBreak":
      return { tableName: "schedule_breaks", key: entityId };
    case "DirectPodiumHeat":
      return { tableName: "podium_heats", key: entityId };
    case "CategoryPodium":
      return { tableName: "category_podiums", key: entityId };
    default:
      return null;
  }
}

async function clearSyncErrorOnEntity(item: LocalOutboxItem): Promise<void> {
  if (item.entity_type === "RegistrationRequest") {
    await localDb.registration_requests.update(item.entity_id, { sync_error: undefined });
    return;
  }
  if (!SYNC_ERROR_ENTITY_TYPES.has(item.entity_type)) return;
  const target = getEntityTableAndKey(item.entity_type, item.entity_id, item.payload);
  if (!target) return;
  const table = localDb.table<Record<string, unknown>, string>(target.tableName);
  const existing = await table.get(target.key);
  if (existing && "sync_error" in existing) {
    const cleaned = { ...existing };
    delete cleaned.sync_error;
    await table.put(cleaned);
  }
}

async function rollbackRejectedEntity(
  sent: LocalOutboxItem,
  errorMessage: string,
  forceFullPullOnConflict: boolean,
): Promise<boolean> {
  const prevKey = outboxPrevKey(sent.mutation_id);
  const metaRow = await localDb.sync_meta.get(prevKey);
  await localDb.sync_meta.delete(prevKey);

  const remainingPending = await localDb.sync_outbox
    .where("status")
    .anyOf("QUEUED", "RETRYING")
    .filter((i) => i.entity_type === sent.entity_type && i.entity_id === sent.entity_id)
    .count();
  if (remainingPending > 0) {
    // Preserve newer queued optimistic edits; unsyncedFields protects them during pull.
    return true;
  }
  if (sent.entity_type === "ControlAction") return true; // Nothing was changed on the phone.
  if (sent.entity_type === ENTRY_PLAYER) {
    // Take back only this player: others added to the same squad meanwhile stay.
    const reg = await localDb.registrations.get(String(sent.payload.registration_id ?? ""));
    if (reg) {
      const team_members = (reg.team_members ?? []).filter((m) => m.member_id !== sent.entity_id);
      await localDb.registrations.put({ ...reg, team_members });
    }
    return true;
  }
  if (forceFullPullOnConflict) {
    return false;
  }

  const target = getEntityTableAndKey(sent.entity_type, sent.entity_id, sent.payload);
  if (!target) return false;
  if (!metaRow || !metaRow.value || typeof metaRow.value !== "object") {
    return false;
  }

  const snapshot = metaRow.value as OutboxSnapshot;
  const table = localDb.table<Record<string, unknown>, string>(target.tableName);
  if (snapshot.existed) {
    const restored: Record<string, unknown> = SYNC_ERROR_ENTITY_TYPES.has(sent.entity_type)
      ? { ...snapshot.record, sync_error: errorMessage }
      : { ...snapshot.record };
    await table.put(restored);
  } else {
    await table.delete(target.key);
  }
  return true;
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

  await localDb.transaction(
    "rw",
    localDb.members,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.members.get(params.entityId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.members.put({ ...params.localRecord, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );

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

  await localDb.transaction(
    "rw",
    localDb.matches,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.matches.get(params.entityId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.matches.put({ ...params.localRecord, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/**
 * Spec 031: save a match's balls (spec 032: or points). Each save carries the whole list, so a save that is still
 * waiting for this match is replaced instead of piling up (and logging a conflict per ball). The
 * first waiting save's snapshot is kept, so a refusal rolls back to before all of them.
 */
export async function enqueueMatchBallsMutation(params: {
  entityId: string;
  payload: Record<string, unknown>;
  localRecord: LocalMatchRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const key = `balls:${params.entityId}`;
  const fieldTimestamps: Record<string, string> = {};
  for (const field of Object.keys(params.payload)) fieldTimestamps[field] = nowIso;
  let item: LocalOutboxItem | null = null;
  await localDb.transaction("rw", localDb.matches, localDb.sync_outbox, localDb.sync_meta, async () => {
    const existing = await localDb.matches.get(params.entityId);
    const waiting = (
      await localDb.sync_outbox.where("entity_id").equals(params.entityId).toArray()
    )
      .filter((i) => i.coalesce_key === key && (i.status === "QUEUED" || i.status === "RETRYING"))
      .sort((a, b) => a.created_at.localeCompare(b.created_at));
    item = {
      mutation_id: generateUuidV4(),
      entity_type: "Match",
      entity_id: params.entityId,
      operation: "UPSERT",
      base_version: existing?.version ?? params.localRecord.version ?? 1,
      payload: params.payload,
      field_timestamps: fieldTimestamps,
      summary: params.summary,
      created_at: waiting[0]?.created_at ?? nowIso,
      retry_count: 0,
      status: "QUEUED",
      coalesce_key: key,
    };
    if (waiting.length > 0) {
      const first = await localDb.sync_meta.get(outboxPrevKey(waiting[0].mutation_id));
      await localDb.sync_meta.put({ key: outboxPrevKey(item.mutation_id), value: first?.value ?? { existed: false } });
      item.base_version = waiting[0].base_version;
      for (const w of waiting) {
        await localDb.sync_outbox.delete(w.mutation_id);
        await localDb.sync_meta.delete(outboxPrevKey(w.mutation_id));
      }
    } else {
      await saveOutboxSnapshot(item.mutation_id, existing);
    }
    await localDb.matches.put({ ...params.localRecord, updated_at: nowIso });
    await localDb.sync_outbox.put(item);
  });
  return item as unknown as LocalOutboxItem;
}

/**
 * Spec 032: a match list (balls or points) reached the server while a newer save of it was already
 * waiting. The newer save builds on what the server now has: without this it would be logged as a
 * conflict, and a refusal would roll back too far.
 */
async function rebaseWaitingMatchLists(sent: LocalOutboxItem, serverVersion: number): Promise<void> {
  await localDb.transaction("rw", localDb.matches, localDb.sync_outbox, localDb.sync_meta, async () => {
    await localDb.matches.update(sent.entity_id, { version: serverVersion });
    const waiting = await localDb.sync_outbox
      .where("entity_id")
      .equals(sent.entity_id)
      .filter((i) => i.coalesce_key === sent.coalesce_key && (i.status === "QUEUED" || i.status === "RETRYING"))
      .toArray();
    for (const item of waiting) {
      await localDb.sync_outbox.update(item.mutation_id, { base_version: serverVersion });
      const key = outboxPrevKey(item.mutation_id);
      const before = (await localDb.sync_meta.get(key))?.value as OutboxSnapshot | undefined;
      if (before?.existed) {
        const record = { ...before.record, ...sent.payload, version: serverVersion };
        await localDb.sync_meta.put({ key, value: { existed: true, record } });
      }
    }
  });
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

  await localDb.transaction(
    "rw",
    localDb.registrations,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.registrations.get(params.entityId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.registrations.put({ ...params.localRecord, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/**
 * Spec 031 FR-005: add a player to an entered team by name, on this phone first. The new card's
 * id is made here, so the player can be picked and scored before the phone is online again.
 */
export async function enqueueEntryPlayer(params: {
  registration: LocalRegistrationRecord;
  name: string;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const payload = { registration_id: params.registration.id, name: params.name.trim() };
  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: ENTRY_PLAYER,
    entity_id: generateUuidV4(),
    operation: "UPSERT",
    base_version: 0,
    payload,
    field_timestamps: { registration_id: nowIso, name: nowIso },
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };
  await localDb.transaction("rw", localDb.registrations, localDb.sync_outbox, async () => {
    const reg = (await localDb.registrations.get(params.registration.id)) ?? params.registration;
    await localDb.registrations.put({
      ...reg,
      team_members: withWaitingPlayers(reg.id, reg.team_members, [item]),
    });
    await localDb.sync_outbox.put(item);
  });
  return item;
}

/** An entry as this phone knows it, with the players added here that still wait to sync (another
 * screen may have stored a newer copy from the server without them). */
export async function localRegistration(id: string): Promise<LocalRegistrationRecord | undefined> {
  const reg = await localDb.registrations.get(id);
  if (!reg) return undefined;
  const waiting = await localDb.sync_outbox
    .where("status")
    .anyOf("QUEUED", "RETRYING")
    .filter((i) => i.entity_type === ENTRY_PLAYER && i.payload.registration_id === id)
    .toArray();
  return waiting.length > 0 ? { ...reg, team_members: withWaitingPlayers(id, reg.team_members, waiting) } : reg;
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
    max_total_per_person: number | null;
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

  await localDb.transaction(
    "rw",
    localDb.festivals,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.festivals.get(params.festivalId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      if (existing) {
        const next: Record<string, unknown> = {
          ...existing,
          ...(params.payload as Partial<LocalFestivalRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.festivals.put(next as unknown as LocalFestivalRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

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

  await localDb.transaction(
    "rw",
    localDb.modules,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.modules.get(params.moduleId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      if (existing) {
        const next: Record<string, unknown> = {
          ...existing,
          live_status: params.liveStatus,
          ...(params.liveStatus === "LIVE" ? { live_started_at: nowIso } : {}),
          ...(params.liveStatus === "COMPLETED" ? { live_ended_at: nowIso } : {}),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.modules.put(next as unknown as LocalModuleRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/**
 * Spec 046: one tap in Control, or its Undo. Control shows what waits by itself (`withWaiting`), so
 * no local table changes here; what the tap did comes back with the next pull.
 */
export async function enqueueControlAction(params: {
  entityId: string;
  payload: Record<string, unknown>;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "ControlAction",
    entity_id: params.entityId,
    operation: "UPSERT",
    base_version: 0,
    payload: params.payload,
    field_timestamps: Object.fromEntries(Object.keys(params.payload).map((k) => [k, nowIso])),
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };
  await localDb.sync_outbox.put(item);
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

  await localDb.transaction(
    "rw",
    localDb.schedule_tracks,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.schedule_tracks.get(params.trackId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      if (params.localRecord) {
        const next: Record<string, unknown> = {
          ...params.localRecord,
          ...(params.payload as Partial<LocalScheduleTrackRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_tracks.put(next as unknown as LocalScheduleTrackRecord);
      } else if (existing) {
        const next: Record<string, unknown> = {
          ...existing,
          ...(params.payload as Partial<LocalScheduleTrackRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_tracks.put(next as unknown as LocalScheduleTrackRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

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

  await localDb.transaction(
    "rw",
    localDb.schedule_blocks,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.schedule_blocks.get(params.blockId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      if (params.localRecord) {
        const next: Record<string, unknown> = {
          ...params.localRecord,
          ...(params.payload as Partial<LocalScheduleBlockRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_blocks.put(next as unknown as LocalScheduleBlockRecord);
      } else if (existing) {
        const next: Record<string, unknown> = {
          ...existing,
          ...(params.payload as Partial<LocalScheduleBlockRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_blocks.put(next as unknown as LocalScheduleBlockRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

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

  await localDb.transaction(
    "rw",
    localDb.schedule_breaks,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.schedule_breaks.get(params.breakId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      if (params.localRecord) {
        const next: Record<string, unknown> = {
          ...params.localRecord,
          ...(params.payload as Partial<LocalScheduleBreakRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_breaks.put(next as unknown as LocalScheduleBreakRecord);
      } else if (existing) {
        const next: Record<string, unknown> = {
          ...existing,
          ...(params.payload as Partial<LocalScheduleBreakRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.schedule_breaks.put(next as unknown as LocalScheduleBreakRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/** Spec 030: queue an offline DirectPodiumHeat creation using a client-generated UUIDv4. */
export async function enqueueDirectPodiumHeatCreate(params: {
  heatId?: string;
  categoryId: string;
  roundNumber: number;
  heatNumber: number;
  label?: string;
  isFinal?: boolean;
  status?: "PENDING" | "IN_PROGRESS" | "COMPLETED";
  participantRegistrationIds?: string[];
  qualifierRegistrationIds?: string[];
  notes?: string;
  recordedById?: string | null;
  summary: string;
}): Promise<{ item: LocalOutboxItem; record: LocalDirectPodiumHeatRecord }> {
  const nowIso = new Date().toISOString();
  const id = params.heatId || generateUuidV4();
  const payload: Record<string, unknown> = {
    category_id: params.categoryId,
    round_number: params.roundNumber,
    heat_number: params.heatNumber,
    label: params.label ?? "",
    is_final: Boolean(params.isFinal),
    status: params.status ?? "PENDING",
    participant_registration_ids: [...(params.participantRegistrationIds ?? [])],
    qualifier_registration_ids: [...(params.qualifierRegistrationIds ?? [])],
    notes: params.notes ?? "",
  };
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(payload)) {
    fieldTimestamps[key] = nowIso;
  }
  const record: LocalDirectPodiumHeatRecord = {
    id,
    category_id: params.categoryId,
    round_number: params.roundNumber,
    heat_number: params.heatNumber,
    label: params.label ?? "",
    is_final: Boolean(params.isFinal),
    status: params.status ?? "PENDING",
    participant_registration_ids: [...(params.participantRegistrationIds ?? [])],
    qualifier_registration_ids: [...(params.qualifierRegistrationIds ?? [])],
    notes: params.notes ?? "",
    recorded_by_id: params.recordedById ?? null,
    version: 0,
    field_updated_at: fieldTimestamps,
    created_at: nowIso,
    updated_at: nowIso,
  };
  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "DirectPodiumHeat",
    entity_id: id,
    operation: "UPSERT",
    base_version: 0,
    payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };
  await localDb.transaction(
    "rw",
    localDb.podium_heats,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.podium_heats.get(id);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.podium_heats.put(record);
      await localDb.sync_outbox.put(item);
    },
  );
  return { item, record };
}

/** Spec 030: queue an offline DirectPodiumHeat update (status, participants, qualifiers, etc.). */
export async function enqueueDirectPodiumHeatUpdate(params: {
  heatId: string;
  baseVersion: number;
  payload: Record<string, unknown>;
  localRecord?: LocalDirectPodiumHeatRecord;
  summary: string;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const fieldTimestamps: Record<string, string> = {};
  for (const key of Object.keys(params.payload)) {
    fieldTimestamps[key] = nowIso;
  }

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "DirectPodiumHeat",
    entity_id: params.heatId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload: params.payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  await localDb.transaction(
    "rw",
    localDb.podium_heats,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.podium_heats.get(params.heatId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      const base = params.localRecord ?? existing;
      if (base) {
        const next: Record<string, unknown> = {
          ...base,
          ...(params.payload as Partial<LocalDirectPodiumHeatRecord>),
          updated_at: nowIso,
        };
        delete next.sync_error;
        await localDb.podium_heats.put(next as unknown as LocalDirectPodiumHeatRecord);
      }
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/** Spec 030: queue an offline CategoryPodium save keyed by category_id. */
export async function enqueueCategoryPodiumSave(params: {
  categoryId: string;
  baseVersion: number;
  podiumPlaces: LocalCategoryPodiumPlaceRecord[];
  winnersPublished: boolean;
  summary: string;
  /** An organizer was asked and saves although the game is not live. */
  overrideNotLive?: boolean;
}): Promise<LocalOutboxItem> {
  const nowIso = new Date().toISOString();
  const normalizedPayloadPlaces = params.podiumPlaces.map((p) => ({
    rank: p.rank,
    registration_id: p.registration_id,
    result_note: (p.result_note ?? "").trim(),
  }));
  const payload: Record<string, unknown> = {
    podium_places: normalizedPayloadPlaces,
    winners_published: params.winnersPublished,
    ...(params.overrideNotLive ? { override_not_live: true } : {}),
  };
  const fieldTimestamps: Record<string, string> = {
    podium_places: nowIso,
    winners_published: nowIso,
  };

  const item: LocalOutboxItem = {
    mutation_id: generateUuidV4(),
    entity_type: "CategoryPodium",
    entity_id: params.categoryId,
    operation: "UPSERT",
    base_version: params.baseVersion,
    payload,
    field_timestamps: fieldTimestamps,
    summary: params.summary,
    created_at: nowIso,
    retry_count: 0,
    status: "QUEUED",
  };

  const localRecord: LocalCategoryPodiumRecord = {
    category_id: params.categoryId,
    podium_places: params.podiumPlaces.map((p) => ({
      ...p,
      result_note: (p.result_note ?? "").trim(),
    })),
    winners_published: params.winnersPublished,
    winners_published_at: params.winnersPublished ? nowIso : null,
    version: params.baseVersion,
    field_updated_at: fieldTimestamps,
    updated_at: nowIso,
  };

  await localDb.transaction(
    "rw",
    localDb.category_podiums,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.category_podiums.get(params.categoryId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.category_podiums.put(localRecord);
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

/** Spec 030: hydrate pulled/bundled heats and podiums while protecting pending local edits. */
export async function hydratePodiumCacheSafely(params: {
  podiumHeats?: ReadonlyArray<Record<string, unknown>>;
  categoryPodiums?: ReadonlyArray<Record<string, unknown>>;
}): Promise<void> {
  const unsyncedFields = await getUnsyncedFieldsByEntity();
  const rejectedEntityErrors = await getRejectedEntityErrors();
  await localDb.transaction(
    "rw",
    [localDb.podium_heats, localDb.category_podiums],
    async () => {
      for (const h of params.podiumHeats || []) {
        const id = String(h.id || "");
        if (!id) continue;
        const existing = await localDb.podium_heats.get(id);
        const protectedFields = unsyncedFields.get(`DirectPodiumHeat:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...h };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`DirectPodiumHeat:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.podium_heats.put(merged as unknown as LocalDirectPodiumHeatRecord);
      }
      for (const cp of params.categoryPodiums || []) {
        const categoryId = String(cp.category_id || "");
        if (!categoryId) continue;
        const existing = await localDb.category_podiums.get(categoryId);
        const protectedFields = unsyncedFields.get(`CategoryPodium:${categoryId}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...cp };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`CategoryPodium:${categoryId}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.category_podiums.put(merged as unknown as LocalCategoryPodiumRecord);
      }
    },
  );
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

  await localDb.transaction(
    "rw",
    localDb.performances,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.performances.get(params.entryId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.performances.put({ ...params.localRecord, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );

  return item;
}

export type PerformanceStageStatusValue =
  | "SCHEDULED"
  | "UP_NEXT"
  | "PERFORMING"
  | "COMPLETED"
  | "ABSENT";

/**
 * Spec 030 US3: queue a `status`-only `PerformanceEntry` update for backstage
 * stepping (permitted offline for scoped Scorers and Organizers).
 * Optionally auto-completes any other currently `PERFORMING` entry in the same category.
 */
export async function enqueuePerformanceStageStatus(params: {
  entryId: string;
  status: PerformanceStageStatusValue;
  autoCompleteCurrent?: boolean;
  summary: string;
}): Promise<LocalOutboxItem[]> {
  const nowIso = new Date().toISOString();
  const createdItems: LocalOutboxItem[] = [];

  await localDb.transaction(
    "rw",
    localDb.performances,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const target = await localDb.performances.get(params.entryId);
      if (params.status === "PERFORMING" && params.autoCompleteCurrent && target?.category_id) {
        const others = await localDb.performances
          .where("category_id")
          .equals(target.category_id)
          .filter((p) => p.id !== params.entryId && p.status === "PERFORMING")
          .toArray();
        for (const other of others) {
          const otherItem: LocalOutboxItem = {
            mutation_id: generateUuidV4(),
            entity_type: "PerformanceEntry",
            entity_id: other.id,
            operation: "UPSERT",
            base_version: other.version ?? 1,
            payload: { status: "COMPLETED" },
            field_timestamps: { status: nowIso },
            summary: `Done: ${other.performer_name || `#${other.order_number}`}`,
            created_at: nowIso,
            retry_count: 0,
            status: "QUEUED",
          };
          await saveOutboxSnapshot(otherItem.mutation_id, other);
          await localDb.performances.put({
            ...other,
            status: "COMPLETED",
            updated_at: nowIso,
          });
          await localDb.sync_outbox.put(otherItem);
          createdItems.push(otherItem);
        }
      }

      const item: LocalOutboxItem = {
        mutation_id: generateUuidV4(),
        entity_type: "PerformanceEntry",
        entity_id: params.entryId,
        operation: "UPSERT",
        base_version: target?.version ?? 1,
        payload: { status: params.status },
        field_timestamps: { status: nowIso },
        summary: params.summary,
        created_at: nowIso,
        retry_count: 0,
        status: "QUEUED",
      };
      await saveOutboxSnapshot(item.mutation_id, target);
      if (target) {
        await localDb.performances.put({
          ...target,
          status: params.status,
          updated_at: nowIso,
        });
      }
      await localDb.sync_outbox.put(item);
      createdItems.push(item);
    },
  );

  return createdItems;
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

  await localDb.transaction(
    "rw",
    localDb.judge_scores,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.judge_scores.get(params.scoreId);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.judge_scores.put({ ...params.localRecord, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );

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
  await localDb.transaction(
    "rw",
    localDb.lineups,
    localDb.sync_outbox,
    localDb.sync_meta,
    async () => {
      const existing = await localDb.lineups.get(record.key);
      await saveOutboxSnapshot(item.mutation_id, existing);
      await localDb.lineups.put({ ...record, updated_at: nowIso });
      await localDb.sync_outbox.put(item);
    },
  );
  return item;
}

async function getRejectedEntityErrors(): Promise<Map<string, string>> {
  const rejected = await localDb.sync_outbox.where("status").equals("REJECTED").toArray();
  const map = new Map<string, string>();
  for (const item of rejected) {
    map.set(`${item.entity_type}:${item.entity_id}`, item.error_message || "Rejected");
  }
  return map;
}

async function pruneScheduleTable(
  table:
    | typeof localDb.schedule_tracks
    | typeof localDb.schedule_blocks
    | typeof localDb.schedule_breaks,
  activeIds: ReadonlyArray<string> | undefined,
  pendingIds: Set<string>,
): Promise<void> {
  if (!Array.isArray(activeIds)) return;
  const activeSet = new Set(activeIds.map(String));
  const localKeys = await table.toCollection().primaryKeys();
  const toDelete = localKeys.filter((id) => !activeSet.has(id) && !pendingIds.has(id));
  if (toDelete.length > 0) {
    await table.bulkDelete(toDelete);
  }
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

/** An event was deleted on the server (ADR 0011): its copies go, changes still waiting here stay. */
async function dropSavedCopies(): Promise<void> {
  const waiting = new Set((await localDb.sync_outbox.toArray()).map((i) => i.entity_id));
  for (const table of [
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
    localDb.podium_heats,
    localDb.category_podiums,
  ]) {
    const keys = (await table.toCollection().primaryKeys()) as string[];
    await table.bulkDelete(savedKeysToDrop(keys, waiting));
  }
}

interface PullOutcome {
  ok: boolean;
  authExpired: boolean;
  openConflictsCount: number;
  lastSyncedAt: string | null;
}

/** A first download on slow mobile internet may take long; what is waiting to be sent may not. */
const PULL_LIMIT_MS = 120_000;
const PUSH_LIMIT_MS = 30_000;
/** A tab in the background can be put to sleep while it holds the turn. Then go on without it. */
const TURN_LIMIT_MS = 20_000;

/**
 * One tab downloads at a time. The next one then only asks what is new, instead of downloading
 * everything again: a browser has six connections to a site, and several full downloads at once left
 * none for the pages.
 */
export async function pullDeltaFromServer(options?: { fullPull?: boolean }): Promise<PullOutcome> {
  if (typeof navigator === "undefined" || !navigator.locks) return pullNow(options);
  const wait = new AbortController();
  const timer = setTimeout(() => wait.abort(), TURN_LIMIT_MS);
  let started = false;
  try {
    return await navigator.locks.request("sync-pull", { signal: wait.signal }, () => {
      started = true;
      clearTimeout(timer);
      return pullNow(options);
    });
  } catch (error) {
    if (started) throw error;
    return pullNow(options);
  } finally {
    clearTimeout(timer);
  }
}

/** True while a first download is on its way, before anything of it is written to the phone. */
let firstDownload = false;
/** What was sent meanwhile, with the version the server gave it: the download may hold an older one. */
const sentMeanwhile = new Map<string, number>();

function dropOlderRows(data: SyncPullResponse): void {
  if (sentMeanwhile.size === 0) return;
  const rows = data as unknown as Record<string, unknown>;
  for (const [key, list] of Object.entries(rows)) {
    if (!Array.isArray(list)) continue;
    rows[key] = list.filter((row: { id?: unknown; version?: unknown } | null) => {
      const sent = sentMeanwhile.get(String(row?.id ?? ""));
      return sent === undefined || typeof row?.version !== "number" || row.version >= sent;
    });
  }
}

/** For a page that needs something from the download: wait for it, but show the page after `ms`. */
export async function pullBriefly(ms = 6000): Promise<void> {
  await Promise.race([
    pullDeltaFromServer().catch(() => null),
    new Promise((done) => setTimeout(done, ms)),
  ]);
}

async function pullNow(options?: { fullPull?: boolean }): Promise<PullOutcome> {
  const since = options?.fullPull
    ? null
    : await getMeta<string | null>("last_pull_cursor", null);
  const url = since
    ? `/api/v1/sync/pull/?since=${encodeURIComponent(since)}`
    : "/api/v1/sync/pull/";

  sentMeanwhile.clear();
  firstDownload = !since;
  let res = await apiFetch<SyncPullResponse>(url, { limitMs: PULL_LIMIT_MS });
  // Many phones load at once: come back in a moment.
  for (let i = 0; res.errorBody?.code === "busy" && i < 20; i++) {
    await new Promise((done) => setTimeout(done, 1500 + Math.random() * 3000));
    res = await apiFetch<SyncPullResponse>(url, { limitMs: PULL_LIMIT_MS });
  }
  firstDownload = false;
  await inFlightPush;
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
  dropOlderRows(data);
  if (data.reset) await dropSavedCopies();
  const unsyncedFields = await getUnsyncedFieldsByEntity();
  const selfProfile = data.self_profile as
    | { id?: string | null; roles?: AuthRoleLike[] }
    | null
    | undefined;
  const incomingRoleSig = buildAuthRoleSignature(selfProfile?.id, selfProfile?.roles);
  const prevRoleSig = await getMeta<string | null>(AUTH_ROLE_SIG_KEY, null);
  const roleDowngradedOrUserChanged =
    prevRoleSig !== null &&
    incomingRoleSig !== null &&
    hasAuthRoleDowngradeOrUserChange(prevRoleSig, incomingRoleSig);

  if (roleDowngradedOrUserChanged && since !== null) {
    await resetCursorAndStripRegistrationNotes();
    await setMeta(AUTH_ROLE_SIG_KEY, incomingRoleSig);
    return pullNow({ fullPull: true });
  }
  const unsyncedLineups = await getUnsyncedLineupFields();
  const waitingPlayers = await localDb.sync_outbox
    .where("status")
    .anyOf("QUEUED", "RETRYING")
    .filter((i) => i.entity_type === ENTRY_PLAYER)
    .toArray();
  const rejectedEntityErrors = await getRejectedEntityErrors();
  const pendingTrackIds = new Set<string>();
  const pendingBlockIds = new Set<string>();
  const pendingBreakIds = new Set<string>();
  for (const key of unsyncedFields.keys()) {
    if (key.startsWith("ScheduleTrack:")) {
      pendingTrackIds.add(key.slice("ScheduleTrack:".length));
    } else if (key.startsWith("ScheduleBlock:")) {
      pendingBlockIds.add(key.slice("ScheduleBlock:".length));
    } else if (key.startsWith("ScheduleBreak:")) {
      pendingBreakIds.add(key.slice("ScheduleBreak:".length));
    }
  }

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
      localDb.podium_heats,
      localDb.category_podiums,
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
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`Festival:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.festivals.put(merged as unknown as LocalFestivalRecord);
      }
      for (const m of data.modules || []) {
        const id = String(m.id || "");
        if (!id) continue;
        const existing = await localDb.modules.get(id);
        const protectedFields = unsyncedFields.get(`ActivityModule:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...m };
        if (!merged.entry_kind && existing?.entry_kind) {
          merged.entry_kind = existing.entry_kind;
        }
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`ActivityModule:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.modules.put(merged as unknown as LocalModuleRecord);
      }
      for (const c of data.categories || []) {
        const id = String(c.id || "");
        if (!id) continue;
        const existing = await localDb.categories.get(id);
        const incoming = c as unknown as Partial<LocalCategoryRecord>;
        const merged: LocalCategoryRecord = {
          ...(existing || {}),
          ...(incoming as LocalCategoryRecord),
        };
        // Preserve staff-only planning duration if an older/restricted payload omits it
        // while keeping explicit null values from the server when present.
        if (
          !("calling_slot_duration_minutes" in incoming) &&
          existing?.calling_slot_duration_minutes !== undefined
        ) {
          merged.calling_slot_duration_minutes = existing.calling_slot_duration_minutes;
        }
        await localDb.categories.put(merged);
      }
      if (roleDowngradedOrUserChanged) {
        await stripRegistrationNotesInTx(unsyncedFields);
      }
      for (const r of data.registrations || []) {
        const id = String(r.id || "");
        if (!id) continue;
        const existing = await localDb.registrations.get(id);
        const protectedFields = unsyncedFields.get(`EventRegistration:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...r };
        if (!("notes" in r) && !protectedFields?.has("notes")) {
          delete merged.notes;
        }
        if (existing && protectedFields) {
          for (const f of protectedFields) {
            if (f in existing) merged[f] = (existing as unknown as Record<string, unknown>)[f];
          }
        }
        const reg = merged as unknown as LocalRegistrationRecord;
        if (waitingPlayers.some((i) => i.payload.registration_id === id)) {
          reg.team_members = withWaitingPlayers(id, reg.team_members, waitingPlayers);
        }
        await localDb.registrations.put(reg);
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
          sync_error: rejectedEntityErrors.get(`RegistrationRequest:${id}`),
          previous_status: undefined,
        });
      }

      for (const tr of data.schedule_tracks || []) {
        const id = String(tr.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_tracks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleTrack:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...tr };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`ScheduleTrack:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.schedule_tracks.put(merged as unknown as LocalScheduleTrackRecord);
      }

      for (const bl of data.schedule_blocks || []) {
        const id = String(bl.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_blocks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleBlock:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...bl };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`ScheduleBlock:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.schedule_blocks.put(merged as unknown as LocalScheduleBlockRecord);
      }

      for (const br of data.schedule_breaks || []) {
        const id = String(br.id || "");
        if (!id) continue;
        const existing = await localDb.schedule_breaks.get(id);
        const protectedFields = unsyncedFields.get(`ScheduleBreak:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...br };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`ScheduleBreak:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.schedule_breaks.put(merged as unknown as LocalScheduleBreakRecord);
      }

      // Spec 024 (T070): prune server-deleted schedule rows while skipping pending outbox edits.
      await pruneScheduleTable(
        localDb.schedule_tracks,
        data.schedule_track_ids,
        pendingTrackIds,
      );
      await pruneScheduleTable(
        localDb.schedule_blocks,
        data.schedule_block_ids,
        pendingBlockIds,
      );
      await pruneScheduleTable(
        localDb.schedule_breaks,
        data.schedule_break_ids,
        pendingBreakIds,
      );

      // Spec 030: hydrate pulled mass-start heats and direct podium placements.
      const incomingHeats =
        (data as { podium_heats?: Array<Record<string, unknown>> }).podium_heats || [];
      for (const h of incomingHeats) {
        const id = String(h.id || "");
        if (!id) continue;
        const existing = await localDb.podium_heats.get(id);
        const protectedFields = unsyncedFields.get(`DirectPodiumHeat:${id}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...h };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`DirectPodiumHeat:${id}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.podium_heats.put(merged as unknown as LocalDirectPodiumHeatRecord);
      }

      const incomingPodiums =
        (data as { category_podiums?: Array<Record<string, unknown>> }).category_podiums || [];
      for (const cp of incomingPodiums) {
        const categoryId = String(cp.category_id || "");
        if (!categoryId) continue;
        const existing = await localDb.category_podiums.get(categoryId);
        const protectedFields = unsyncedFields.get(`CategoryPodium:${categoryId}`);
        const merged: Record<string, unknown> = { ...(existing || {}), ...cp };
        delete merged.sync_error;
        if (existing && protectedFields) {
          for (const field of protectedFields) {
            if (field in existing) {
              merged[field] = (existing as unknown as Record<string, unknown>)[field];
            }
          }
        }
        const rejErr = rejectedEntityErrors.get(`CategoryPodium:${categoryId}`);
        if (rejErr && !protectedFields) merged.sync_error = rejErr;
        await localDb.category_podiums.put(merged as unknown as LocalCategoryPodiumRecord);
      }

      await localDb.sync_meta.put({ key: "last_pull_cursor", value: data.next_cursor });
      if (incomingRoleSig !== null) {
        await localDb.sync_meta.put({ key: AUTH_ROLE_SIG_KEY, value: incomingRoleSig });
      }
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

async function _executeSyncNow(onlySend = false): Promise<SyncRunOutcome> {
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    return {
      authExpired: false,
      pushed: 0,
      pulled: false,
      openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
      lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
      rejected: [],
    };
  }

  let pushed = 0;
  let needsFullPull = false;
  const rejected: SyncRejectedItem[] = [];

  // Changes the server could not handle just now. They stay on the phone for the next sync.
  const again = new Set<string>();

  while (true) {
    const pending = pushOrder(
      await localDb.sync_outbox.where("status").anyOf("QUEUED", "RETRYING").toArray(),
    ).filter((item) => !again.has(item.mutation_id));

    if (pending.length === 0) break;

    const batch = pending.slice(0, 50);
    const res = await apiFetch<SyncPushResponse>("/api/v1/sync/push/", {
      method: "POST",
      limitMs: PUSH_LIMIT_MS,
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
        rejected,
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
        rejected,
      };
    }

    const appliedEntityKeys = new Set<string>();
    const rejectedInBatch: Array<{ sent: LocalOutboxItem | undefined; errorMessage: string }> = [];

    for (const r of res.data.results) {
      const sent = batch.find((b) => b.mutation_id === r.mutation_id);
      if (
        r.status === "APPLIED" ||
        r.status === "ALREADY_APPLIED" ||
        r.status === "MERGED_WITH_CONFLICT"
      ) {
        await localDb.sync_outbox.delete(r.mutation_id);
        await localDb.sync_meta.delete(outboxPrevKey(r.mutation_id));
        if (sent && onlySend && r.server_version) sentMeanwhile.set(sent.entity_id, r.server_version);
        if (sent) {
          appliedEntityKeys.add(`${sent.entity_type}:${sent.entity_id}`);
          if (sent.coalesce_key?.startsWith("balls:") && r.server_version) {
            await rebaseWaitingMatchLists(sent, r.server_version);
          }
        }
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
      } else if (r.status === "TRY_AGAIN") {
        again.add(r.mutation_id);
        await localDb.sync_outbox.update(r.mutation_id, {
          status: "RETRYING",
          retry_count: (sent?.retry_count ?? 0) + 1,
          error_message: r.detail || "server_error",
        });
      } else {
        const errorCode =
          typeof r.error_code === "string" && r.error_code.trim()
            ? r.error_code.trim()
            : "";
        const detail = r.detail || r.status;
        const errorMessage = errorCode || detail;
        await localDb.sync_outbox.update(r.mutation_id, {
          status: "REJECTED",
          error_message: errorMessage,
        });
        rejected.push({
          mutation_id: r.mutation_id,
          entity_type: sent?.entity_type ?? "",
          entity_id: r.entity_id || sent?.entity_id || "",
          status: r.status,
          error_code: errorCode,
          detail,
        });
        rejectedInBatch.push({ sent, errorMessage });
      }
    }

    // Second pass: roll back rejected rows in reverse batch order so the earliest
    // rejected mutation's pre-batch snapshot wins while all outbox_prev:* keys are deleted.
    const batchIndex = new Map(batch.map((item, idx) => [item.mutation_id, idx]));
    const orderedRejected = [...rejectedInBatch].sort(
      (a, b) =>
        (b.sent ? (batchIndex.get(b.sent.mutation_id) ?? -1) : -1) -
        (a.sent ? (batchIndex.get(a.sent.mutation_id) ?? -1) : -1),
    );
    for (const { sent, errorMessage } of orderedRejected) {
      if (!sent) {
        needsFullPull = true;
        continue;
      }
      if (sent.entity_type === "RegistrationRequest") {
        const existingReq = await localDb.registration_requests.get(sent.entity_id);
        if (existingReq) {
          await localDb.registration_requests.update(sent.entity_id, {
            sync_pending: false,
            sync_error: errorMessage,
            ...(existingReq.previous_status
              ? { status: existingReq.previous_status, previous_status: undefined }
              : {}),
          });
        }
      } else {
        const rolledBack = await rollbackRejectedEntity(
          sent,
          errorMessage,
          appliedEntityKeys.has(`${sent.entity_type}:${sent.entity_id}`),
        );
        if (!rolledBack) {
          needsFullPull = true;
        }
      }
    }

    if (batch.length < 50) break;
  }

  if (again.size > 0 || onlySend) {
    // As after a failed push: a pull now could put old values over what still waits here.
    return {
      authExpired: false,
      pushed,
      pulled: false,
      openConflictsCount: await getMeta<number>("open_conflicts_count", 0),
      lastSyncedAt: await getMeta<string | null>("last_synced_at", null),
      rejected,
    };
  }

  const pull = await pullDeltaFromServer(needsFullPull ? { fullPull: true } : undefined);
  return {
    authExpired: pull.authExpired,
    pushed,
    pulled: pull.ok,
    openConflictsCount: pull.openConflictsCount,
    lastSyncedAt: pull.lastSyncedAt,
    rejected,
  };
}

/** Something saved while a sync was already past its sending part goes out right after it, and not
 * only at the next round. What the server could not take (RETRYING) waits for that round. */
async function _syncUntilSent(): Promise<SyncRunOutcome> {
  const first = await _executeSyncNow();
  const missed = await localDb.sync_outbox.where("status").equals("QUEUED").count();
  if (missed === 0 || first.authExpired || !navigator.onLine) return first;
  const second = await _executeSyncNow();
  return { ...second, pushed: first.pushed + second.pushed, rejected: [...first.rejected, ...second.rejected] };
}

/**
 * A score does not wait for a first download, which can take a minute on slow internet: it is sent
 * beside it. Every other sync joins the one that is running.
 */
export function runSyncNow(): Promise<SyncRunOutcome> {
  if (inFlightSync && firstDownload) {
    inFlightPush ??= _executeSyncNow(true).finally(() => {
      inFlightPush = null;
    });
    return inFlightPush;
  }
  if (!inFlightSync) {
    inFlightSync = _syncUntilSent().finally(() => {
      inFlightSync = null;
    });
  }
  return inFlightSync;
}

export async function dismissRejectedMutation(mutationId: string): Promise<void> {
  const item = await localDb.sync_outbox.get(mutationId);
  await localDb.sync_outbox.delete(mutationId);
  await localDb.sync_meta.delete(outboxPrevKey(mutationId));
  if (item) {
    await clearSyncErrorOnEntity(item);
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
  } else if (item) {
    await clearSyncErrorOnEntity(item);
  }
}

const AUTH_ROLE_SIG_KEY = "last_auth_role_signature";

export interface AuthRoleLike {
  role?: string;
  scope_festival_id?: string | null;
  scope_module_id?: string | null;
  scope_team_id?: string | null;
}

interface ParsedRoleSignature {
  id: string;
  roles: string[];
}

function serializeRoleKey(r: AuthRoleLike): string {
  return `${r.role ?? ""}:${r.scope_festival_id ?? ""}:${r.scope_module_id ?? ""}:${r.scope_team_id ?? ""}`;
}

export function buildAuthRoleSignature(
  memberId: string | null | undefined,
  roles: readonly AuthRoleLike[] | undefined,
): string | null {
  if (!memberId) return null;
  const uniqueRoles = Array.from(new Set((roles ?? []).map(serializeRoleKey))).sort();
  const parsed: ParsedRoleSignature = { id: memberId, roles: uniqueRoles };
  return JSON.stringify(parsed);
}

export function hasAuthRoleDowngradeOrUserChange(
  prevSig: string,
  nextSig: string,
): boolean {
  if (prevSig === nextSig) return false;
  try {
    const prev = JSON.parse(prevSig) as ParsedRoleSignature;
    const next = JSON.parse(nextSig) as ParsedRoleSignature;
    if (prev.id !== next.id) return true;
    const nextSet = new Set(next.roles);
    return prev.roles.some((roleKey) => !nextSet.has(roleKey));
  } catch {
    return true;
  }
}

async function stripRegistrationNotesInTx(
  unsyncedFields: Map<string, Set<string>>,
): Promise<void> {
  const allRegs = await localDb.registrations.toArray();
  const updated: LocalRegistrationRecord[] = [];
  for (const reg of allRegs) {
    if (reg.notes === undefined && !Object.prototype.hasOwnProperty.call(reg, "notes")) {
      continue;
    }
    const protectedFields = unsyncedFields.get(`EventRegistration:${reg.id}`);
    if (protectedFields?.has("notes")) continue;
    const copy = { ...reg };
    delete copy.notes;
    updated.push(copy);
  }
  if (updated.length > 0) {
    await localDb.registrations.bulkPut(updated);
  }
}

export async function resetCursorAndStripRegistrationNotes(): Promise<void> {
  try {
    const unsyncedFields = await getUnsyncedFieldsByEntity();
    await localDb.transaction(
      "rw",
      [localDb.registrations, localDb.sync_meta],
      async () => {
        await stripRegistrationNotesInTx(unsyncedFields);
        await localDb.sync_meta.delete("last_pull_cursor");
      },
    );
  } catch {
    // Never fail auth flows due to IndexedDB errors in restricted contexts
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
  await localDb.registrations.clear();
  await localDb.sync_meta.delete("last_pull_cursor");
  await localDb.sync_meta.delete(AUTH_ROLE_SIG_KEY);
  return { cleared: true };
}

export async function clearOfflineCacheOnLogout(): Promise<void> {
  try {
    const result = await clearOfflineCacheSafely();
    if (!result.cleared) {
      // Preserve pending/retrying sync_outbox edits, but still clear pull cursor
      // and strip private notes from registrations without a pending notes edit.
      await resetCursorAndStripRegistrationNotes();
    }
    await localDb.sync_meta.delete(AUTH_ROLE_SIG_KEY);
    // What the news page keeps for writing without internet. News that waits to be sent stays.
    await localDb.sync_meta.where("key").startsWith("news_write:").delete();
    // The last Control board (spec 046). Its taps that wait to be sent stay.
    await localDb.sync_meta.where("key").startsWith("control:").delete();
  } catch {
    // Never block logout on IndexedDB errors in restricted contexts
  }
}

/**
 * Store matches that came from a list reply. Lists leave a match's balls out (spec 031): this
 * keeps the phone's own balls, so a list never shrinks the score the Scorer is working from.
 */
export async function putListedMatches(list: LocalMatchRecord[]): Promise<void> {
  if (!list.length) return;
  const locals = await localDb.matches.bulkGet(list.map((m) => m.id));
  await localDb.matches.bulkPut(list.map((m, i) => withLocalBalls(m, locals[i] ?? undefined)));
}
