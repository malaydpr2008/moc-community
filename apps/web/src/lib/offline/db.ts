import Dexie, { type Table } from "dexie";

export interface LocalMemberRecord {
  id: string;
  full_name: string;
  phone?: string;
  email?: string;
  avatar_url?: string | null;
  date_of_birth?: string | null;
  age_group?: string;
  gender?: string;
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
  entries_open_at?: string | null;
  entries_close_at?: string | null;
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
  is_current?: boolean;
  short_name?: string;
  short_name_hi?: string;
  cover_url?: string | null;
  status: string;
  modules_count?: number;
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
  template_type: string;
  template_config: Record<string, unknown>;
  rules_summary?: string;
  rules_summary_hi?: string;
  display_order?: number;
  categories_count?: number;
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
  is_guest?: boolean;
  team_members?: Array<{
    id?: string;
    member_id?: string | null;
    display_name: string;
    guest_name?: string;
    role_label?: string;
    roles?: string[];
    age_group?: string;
    avatar_url?: string | null;
  }>;
  /** Spec 017: the team game's roles, how many play, and the lasting team. */
  team_roles?: Array<{ code?: string; en: string; hi: string; one?: boolean }>;
  lineup_size?: number | null;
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
  side_b_name: string;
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
  }
}

export const localDb = new CommunityLocalDB();
