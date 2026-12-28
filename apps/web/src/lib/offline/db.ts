import Dexie, { type Table } from "dexie";

export interface LocalMemberRecord {
  id: string;
  full_name: string;
  phone?: string;
  email?: string;
  avatar_url?: string | null;
  date_of_birth?: string | null;
  approx_age?: number | null;
  age_group?: string;
  gender?: string;
  father_or_spouse_name?: string;
  village_unit?: string;
  district?: string;
  address?: string;
  work_occupation?: string;
  skills_interests?: string[];
  preferred_language?: string;
  directory_opt_in?: boolean;
  is_guest_profile?: boolean;
  claim_code?: string | null;
  version?: number;
  updated_at?: string;
  scope?: "self" | "directory" | "guest";
}

export interface LocalFestivalRecord {
  id: string;
  title: string;
  /** Spec 011: the kind of event and who may join. */
  event_type?: { slug: string; name: string; name_hi: string; icon: string } | null;
  who_can_join?: "MEMBERS" | "STAFF";
  public_intake_open?: boolean;
  max_sports_per_person?: number | null;
  max_cultural_per_person?: number | null;
  max_total_per_person?: number | null;
  entries_open_at?: string | null;
  entries_close_at?: string | null;
  /** ADR 0017: only a site admin changes the lists. */
  lists_locked?: boolean;
  title_hi?: string;
  slug: string;
  description?: string;
  description_hi?: string;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string;
  venue_hi?: string;
  is_published: boolean;
  is_casual_bucket?: boolean;
  is_practice?: boolean;
  is_current?: boolean;
  short_name?: string;
  short_name_hi?: string;
  cover_url?: string | null;
  /** Spec 032: the organization that runs the event. */
  organizer_name?: string;
  organizer_name_hi?: string;
  organizer_logo_url?: string | null;
  status: string;
  modules_count?: number;
  /** Spec 028: whether people can be nominated for an honour. */
  nominations_open?: boolean;
  /** Spec 051: whether people can offer to help. */
  volunteers_open?: boolean;
  nominations_close_at?: string | null;
  version?: number;
  updated_at?: string;
}

export interface LocalModuleRecord {
  id: string;
  festival_id: string;
  name: string;
  name_hi?: string;
  slug: string;
  kind: string;
  entry_kind?: string;
  template_type: string;
  template_config: Record<string, unknown>;
  rules_summary?: string;
  rules_summary_hi?: string;
  display_order?: number;
  live_status?: "UPCOMING" | "LIVE" | "COMPLETED";
  live_started_at?: string | null;
  live_ended_at?: string | null;
  /** Its own closing time; empty when it closes with the event. */
  entries_close_at?: string | null;
  intake_prompts?: unknown;
  rules_declaration_required?: boolean;
  rules_declaration_text?: string;
  rules_declaration_text_hi?: string;
  categories_count?: number;
  /** Spec 038: groups a visitor should hear about, and the group when it is the only one. */
  open_categories_count?: number;
  only_open_category?: { name: string; name_hi: string; entry_type: string } | null;
  registrations_count?: number;
  version?: number;
  updated_at?: string;
}

export interface LocalCategoryRecord {
  id: string;
  module_id: string;
  name: string;
  name_hi?: string;
  entry_type: string;
  format: string;
  age_group_filter?: string;
  gender_filter?: string;
  /** Spec 011: the library group (who fits) and the day ages are counted on. */
  division?: {
    id: string;
    name: string;
    name_hi: string;
    age_min: number | null;
    age_max: number | null;
    gender: string;
  } | null;
  age_on?: string | null;
  max_participants?: number | null;
  registration_open: boolean;
  winners_published?: boolean;
  winners_published_at?: string | null;
  registrations_count?: number;
  matches_count?: number;
  performances_count?: number;
  /** A match is being played, or the programme is on the stage. */
  on_now?: boolean;
  /** Spec 062: "WAITING", "LIVE" or "OVER"; "" when it is no stage programme. */
  stage_state?: string;
  /** Spec 030: stage calling queue configuration and live slots. */
  calling_queue_locked?: boolean;
  calling_session_starts_at?: string | null;
  calling_slot_duration_minutes?: number | null;
  calling_stage_label?: string;
  calling_stage_label_hi?: string;
  now_on_stage_slot?: number | null;
  up_next_slot?: number | null;
  version?: number;
  updated_at?: string;
}

export interface LocalRegistrationRecord {
  id: string;
  category_id: string;
  member_id?: string | null;
  team_id?: string | null;
  display_name: string;
  age_group?: string;
  avatar_url?: string | null;
  village_unit?: string;
  needs_partner?: boolean;
  requested_partner_name?: string;
  notes?: string;
  is_guest?: boolean;
  team_members?: Array<{
    id?: string;
    member_id?: string | null;
    display_name: string;
    guest_name?: string;
    village_unit?: string;
    role_label?: string;
    roles?: string[];
    age_group?: string;
    avatar_url?: string | null;
  }>;
  /** Spec 017: the team game's roles, how many play, and the lasting team. */
  team_roles?: Array<{ code?: string; en: string; hi: string; one?: boolean }>;
  lineup_size?: number | null;
  /** Spec 031: most players in the squad, checked on the phone when a player is added offline. */
  squad_max?: number | null;
  lasting_team_id?: string | null;
  status: string;
  seed_number?: number | null;
  version?: number;
  updated_at?: string;
}

export interface LocalMatchRecord {
  id: string;
  category_id: string;
  category_name?: string;
  category_name_hi?: string;
  category_format?: string;
  module_id?: string;
  module_name?: string;
  module_name_hi?: string;
  module_slug?: string;
  module_template_type?: string;
  module_template_config?: Record<string, unknown>;
  festival_id?: string;
  festival_slug?: string;
  festival_title?: string;
  is_casual?: boolean;
  round_label: string;
  round_label_hi?: string;
  stage?: string;
  group_label?: string;
  round_number: number;
  bracket_position?: number | null;
  next_match_id?: string | null;
  next_match_slot?: string;
  scheduled_at?: string | null;
  court_or_table?: string;
  side_a_registration_id?: string | null;
  side_b_registration_id?: string | null;
  side_a_name: string;
  side_a_name_hi?: string;
  side_b_name: string;
  side_b_name_hi?: string;
  side_a_seed?: number | null;
  side_b_seed?: number | null;
  score_payload: Record<string, unknown>;
  winner_registration_id?: string | null;
  winner_side?: string;
  is_draw?: boolean;
  status: string;
  notes?: string;
  recorded_by_id?: string | null;
  version?: number;
  updated_at?: string;
}

/** Spec 017: one side's playing players for a match; keyed by `${match_id}:${side}`. */
export interface LocalLineupRecord {
  key: string;
  id: string;
  match_id: string;
  side: "A" | "B";
  players: string[];
  captain: string;
  keeper: string;
  version?: number;
  updated_at?: string;
}

export interface LocalOutboxItem {
  mutation_id: string;
  entity_type: string;
  entity_id: string;
  operation: "UPSERT";
  base_version: number;
  payload: Record<string, unknown>;
  field_timestamps: Record<string, string>;
  summary: string;
  created_at: string;
  retry_count: number;
  status: "QUEUED" | "RETRYING" | "REJECTED";
  error_message?: string;
  /** Spec 031: a later save with the same key replaces this one while it waits (not indexed). */
  coalesce_key?: string;
  /** ADR 0022: when it was sent off. Only changes left by an older app have none (not indexed). */
  direct_at?: number;
  /** ADR 0022: the values the person saw (not indexed). Changes of an older app have none. */
  seen?: Record<string, unknown>;
}

export interface LocalSyncMeta {
  key: string;
  value: unknown;
}

export interface GenericLocalEntity {
  id: string;
  [key: string]: unknown;
}

export interface LocalPerformanceRecord {
  id: string;
  category_id: string;
  registration_id: string;
  performer_name: string;
  performer_name_hi?: string;
  performer_age_group?: string;
  performer_avatar_url?: string | null;
  is_group?: boolean;
  title_or_topic: string;
  order_number: number;
  status: string;
  computed_total_score?: number | null;
  final_rank?: number | null;
  award_label?: string;
  remarks?: string;
  public_judge_breakdown?: Array<{
    judge_label: string;
    criterion_scores: Record<string, number>;
    total_score: number;
  }>;
  version?: number;
  updated_at?: string;
}

export interface LocalJudgeScoreRecord {
  id: string;
  entry_id: string;
  category_id: string;
  judge_member_id: string;
  criterion_scores: Record<string, number>;
  total_score: number;
  comment: string;
  is_submitted: boolean;
  version?: number;
  updated_at?: string;
}

export interface LocalRegistrationRequestRecord {
  id: string;
  festival_id: string;
  reference_code: string;
  request_type: "NEW" | "ADD_EVENTS" | "CORRECTION";
  status: "WAITING" | "AUTO_ADDED" | "APPROVED" | "MERGED" | "REJECTED" | "UNDONE";
  full_name: string;
  father_or_spouse_name?: string;
  gender?: string;
  date_of_birth?: string | null;
  approx_age?: number | null;
  village_unit?: string;
  district?: string;
  phone?: string;
  phone_raw?: string;
  is_on_behalf?: boolean;
  submitted_by_name?: string;
  submitted_by_phone?: string;
  submitted_by_phone_raw?: string;
  items: Array<{
    category_id?: string;
    module_label?: string;
    module_label_hi?: string;
    category_label?: string;
    category_label_hi?: string;
    partner_mode?: "NONE" | "NAMED" | "LOOKING";
    partner_name?: string;
    partner_phone?: string;
    partner_phone_raw?: string;
    team_mode?: string;
    team_name?: string;
    team_players?: string[];
    performance_title?: string;
    warnings?: string[];
  }>;
  is_late?: boolean;
  team_player_matches?: Array<Record<string, unknown>>;
  correction_note?: string;
  warnings?: Array<Record<string, unknown>>;
  matched_member_id?: string | null;
  matched_member_summary?: Record<string, unknown> | null;
  candidate_matches?: Array<Record<string, unknown>>;
  created_registration_ids?: string[];
  reviewed_by_name?: string;
  reviewed_at?: string | null;
  review_note?: string;
  previous_status?: LocalRegistrationRequestRecord["status"];
  sync_pending?: boolean;
  sync_error?: string;
  version?: number;
  created_at?: string;
  updated_at?: string;
}

export interface LocalScheduleTrackRecord {
  id: string;
  festival_id: string;
  activity_module_id?: string | null;
  title: string;
  title_hi?: string;
  day_number: number;
  default_item_minutes: number;
  state: "NOT_STARTED" | "RUNNING" | "PAUSED_BREAK" | "COMPLETED";
  planned_start_time?: string | null;
  anchor_started_at?: string | null;
  active_offset_minutes: number;
  display_order: number;
  version?: number;
  field_updated_at?: Record<string, string>;
  created_at?: string;
  updated_at?: string;
}

export interface LocalScheduleBlockRecord {
  id: string;
  track_id: string;
  category_id?: string | null;
  match_id?: string | null;
  performance_id?: string | null;
  title?: string;
  title_hi?: string;
  order_index: number;
  duration_minutes: number;
  state: "QUEUED" | "IN_PROGRESS" | "COMPLETED" | "SKIPPED";
  actual_started_at?: string | null;
  actual_ended_at?: string | null;
  after_break_id?: string | null;
  version?: number;
  field_updated_at?: Record<string, string>;
  created_at?: string;
  updated_at?: string;
}

export interface LocalScheduleBreakRecord {
  id: string;
  festival_id: string;
  day_number: number;
  title: string;
  title_hi?: string;
  planned_duration_minutes: number;
  state: "PLANNED" | "ACTIVE" | "RESUMED";
  actual_started_at?: string | null;
  actual_resumed_at?: string | null;
  display_order: number;
  version?: number;
  field_updated_at?: Record<string, string>;
  created_at?: string;
  updated_at?: string;
}

/** Spec 030: mass-start / multi-heat grouping within a DIRECT_PODIUM category. */
export interface LocalDirectPodiumHeatRecord {
  id: string;
  category_id: string;
  round_number: number;
  heat_number: number;
  label?: string;
  is_final?: boolean;
  status: "PENDING" | "IN_PROGRESS" | "COMPLETED";
  participant_registration_ids: string[];
  qualifier_registration_ids: string[];
  notes?: string;
  recorded_by_id?: string | null;
  version?: number;
  field_updated_at?: Record<string, string>;
  created_at?: string;
  updated_at?: string;
}

/** Spec 030: offline-synced direct podium placements per category. */
export interface LocalCategoryPodiumPlaceRecord {
  rank: 1 | 2 | 3;
  registration_id: string;
  name?: string;
  name_hi?: string;
  avatar_url?: string | null;
  result_note?: string;
}

export interface LocalCategoryPodiumRecord {
  category_id: string;
  podium_places: LocalCategoryPodiumPlaceRecord[];
  winners_published: boolean;
  winners_published_at?: string | null;
  version?: number;
  field_updated_at?: Record<string, string>;
  updated_at?: string;
}

/** Spec 013: news with its photo that waits to be sent (`offline/news-outbox.ts`). */
export interface LocalNewsItem {
  id: string;
  festival_slug: string;
  /** Only this person may send it. */
  author_id: string;
  kind: string;
  line: string;
  subject_type: string;
  subject_id: string;
  heading: string;
  body: string;
  photo_public: boolean;
  /** Bytes and not a Blob: older iPhones lose stored Blobs. */
  photo: ArrayBuffer | null;
  photo_type: string;
  /** For the list on the phone: the words as the writer saw them. */
  title: string;
  created_at: string;
  status: "QUEUED" | "REFUSED";
  error: string;
}

export class CommunityLocalDB extends Dexie {
  members!: Table<LocalMemberRecord, string>;
  festivals!: Table<LocalFestivalRecord, string>;
  modules!: Table<LocalModuleRecord, string>;
  categories!: Table<LocalCategoryRecord, string>;
  registrations!: Table<LocalRegistrationRecord, string>;
  matches!: Table<LocalMatchRecord, string>;
  performances!: Table<LocalPerformanceRecord, string>;
  judge_scores!: Table<LocalJudgeScoreRecord, string>;
  lineups!: Table<LocalLineupRecord, string>;
  registration_requests!: Table<LocalRegistrationRequestRecord, string>;
  schedule_tracks!: Table<LocalScheduleTrackRecord, string>;
  schedule_blocks!: Table<LocalScheduleBlockRecord, string>;
  schedule_breaks!: Table<LocalScheduleBreakRecord, string>;
  podium_heats!: Table<LocalDirectPodiumHeatRecord, string>;
  category_podiums!: Table<LocalCategoryPodiumRecord, string>;
  news_outbox!: Table<LocalNewsItem, string>;
  sync_outbox!: Table<LocalOutboxItem, string>;
  sync_meta!: Table<LocalSyncMeta, string>;

  constructor() {
    super("moc_community_local");
    this.version(1).stores({
      members: "id, is_guest_profile, directory_opt_in, scope, updated_at",
      festivals: "id, slug, status",
      modules: "id, festival_id, slug",
      categories: "id, module_id",
      registrations: "id, category_id, member_id",
      matches: "id, category_id, status",
      performances: "id, category_id, order_number",
      judge_scores: "id, entry_id, judge_member_id",
      sync_outbox: "mutation_id, status, entity_type, entity_id, created_at",
      sync_meta: "key",
    });
    this.version(2).stores({
      members: "id, is_guest_profile, directory_opt_in, scope, updated_at",
      festivals: "id, slug, status, is_casual_bucket",
      modules: "id, festival_id, slug, kind",
      categories: "id, module_id, format",
      registrations: "id, category_id, member_id, status",
      matches: "id, category_id, status, round_number, is_casual",
      performances: "id, category_id, order_number",
      judge_scores: "id, entry_id, judge_member_id",
      sync_outbox: "mutation_id, status, entity_type, entity_id, created_at",
      sync_meta: "key",
    });
    this.version(3).stores({
      members: "id, is_guest_profile, directory_opt_in, scope, updated_at",
      festivals: "id, slug, status, is_casual_bucket",
      modules: "id, festival_id, slug, kind",
      categories: "id, module_id, format",
      registrations: "id, category_id, member_id, status",
      matches: "id, category_id, status, round_number, is_casual",
      performances: "id, category_id, order_number, registration_id",
      judge_scores: "id, entry_id, category_id, judge_member_id, [entry_id+judge_member_id]",
      sync_outbox: "mutation_id, status, entity_type, entity_id, created_at",
      sync_meta: "key",
    });
    // Spec 017: playing lineups.
    this.version(4).stores({
      lineups: "key, match_id",
    });
    // Spec 023: staff-only pre-registration review requests.
    this.version(5).stores({
      registration_requests: "id, festival_id, status, request_type, reference_code, updated_at",
    });
    // Spec 024: registration caps, live status, and parallel schedule tables.
    this.version(6).stores({
      schedule_tracks: "id, festival_id, activity_module_id, day_number, state, updated_at",
      schedule_blocks: "id, track_id, category_id, match_id, order_index, state, updated_at",
      schedule_breaks: "id, festival_id, day_number, state, updated_at",
    });
    // Spec 030: mass-start heats and direct podium placements.
    this.version(7).stores({
      podium_heats: "id, category_id, round_number, heat_number, status, updated_at",
      category_podiums: "category_id, winners_published, updated_at",
    });
    // Spec 013: news with its photo, waiting to be sent.
    this.version(8).stores({
      news_outbox: "id, created_at",
    });
  }
}

export const localDb = new CommunityLocalDB();
