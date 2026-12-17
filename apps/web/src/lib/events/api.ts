/** Typed API wrappers over @moc-community/api-client for Slice 03 Events, Fixtures & Casual. */

import {
  apiFetch,
  type ActivityModule,
  type CategoryDetail,
  type EventCategory,
  type EventRegistrationPublic,
  type FestivalDetail,
  type FestivalList,
  type MatchPublic,
  type ModulePreset,
  type OfflineBundle,
  type StandingsRow,
  type WorkAssignmentsResponse,
} from "@moc-community/api-client";

export async function fetchModulePresets() {
  return apiFetch<ModulePreset[]>("/api/v1/module-presets/");
}

export async function fetchFestivals(includeDrafts = false) {
  const qs = includeDrafts ? "?include_drafts=true" : "";
  return apiFetch<FestivalList[]>(`/api/v1/festivals/${qs}`);
}

export async function createFestival(payload: {
  title: string;
  description?: string;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string;
  is_published?: boolean;
  status?: string;
}) {
  return apiFetch<FestivalDetail>("/api/v1/festivals/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchFestivalDetail(slug: string) {
  return apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`);
}

export async function updateFestival(
  slug: string,
  payload: Partial<{
    title: string;
    description: string;
    start_date: string | null;
    end_date: string | null;
    venue: string;
    is_published: boolean;
    status: string;
  }>,
) {
  return apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function createFestivalModule(
  slug: string,
  payload: {
    preset_key?: string;
    name?: string;
    kind?: string;
    template_type?: string;
    template_config?: Record<string, unknown>;
    rules_summary?: string;
    display_order?: number;
  },
) {
  return apiFetch<ActivityModule>(`/api/v1/festivals/${encodeURIComponent(slug)}/modules/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateModule(
  moduleId: string,
  payload: {
    name?: string;
    template_config?: Record<string, unknown>;
    rules_summary?: string;
    display_order?: number;
  },
) {
  return apiFetch<ActivityModule>(`/api/v1/modules/${moduleId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchModuleDetail(festivalSlug: string, moduleSlug: string) {
  return apiFetch<ActivityModule>(
    `/api/v1/festivals/${encodeURIComponent(festivalSlug)}/modules/${encodeURIComponent(moduleSlug)}/`,
  );
}

export async function createEventCategory(
  moduleId: string,
  payload: {
    name: string;
    entry_type: string;
    format: string;
    age_group_filter?: string;
    gender_filter?: string;
    max_participants?: number | null;
    registration_open?: boolean;
  },
) {
  return apiFetch<EventCategory>(`/api/v1/modules/${moduleId}/categories/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchCategoryDetail(categoryId: string) {
  return apiFetch<CategoryDetail>(`/api/v1/categories/${categoryId}/`);
}

export async function createCategoryRegistration(
  categoryId: string,
  payload: {
    member_id?: string | null;
    team_name?: string;
    teammates?: Array<{ member_id?: string | null; guest_name?: string; role_label?: string }>;
    seed_number?: number | null;
    status?: string;
  },
) {
  return apiFetch<EventRegistrationPublic>(`/api/v1/categories/${categoryId}/registrations/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateRegistration(
  registrationId: string,
  payload: {
    status?: string;
    seed_number?: number | null;
    team_name?: string;
    teammates?: Array<{ member_id?: string | null; guest_name?: string; role_label?: string }>;
  },
) {
  return apiFetch<EventRegistrationPublic>(`/api/v1/registrations/${registrationId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function generateBracket(
  categoryId: string,
  payload: { checked_in_only?: boolean; confirm_replace?: boolean } = {},
) {
  return apiFetch<MatchPublic[]>(`/api/v1/categories/${categoryId}/generate-bracket/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function generateRoundRobin(
  categoryId: string,
  payload: { checked_in_only?: boolean; confirm_replace?: boolean } = {},
) {
  return apiFetch<MatchPublic[]>(`/api/v1/categories/${categoryId}/generate-round-robin/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchCategoryStandings(categoryId: string) {
  return apiFetch<StandingsRow[]>(`/api/v1/categories/${categoryId}/standings/`);
}

export async function createManualMatch(
  categoryId: string,
  payload: {
    side_a_registration_id: string;
    side_b_registration_id: string;
    round_label: string;
    round_number?: number;
    court_or_table?: string;
    notes?: string;
  },
) {
  return apiFetch<MatchPublic>(`/api/v1/categories/${categoryId}/matches/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchMatchDetail(matchId: string) {
  return apiFetch<MatchPublic>(`/api/v1/matches/${matchId}/`);
}

export async function updateMatchScore(
  matchId: string,
  payload: {
    score_payload?: Record<string, unknown>;
    status?: string;
    winner_side?: string;
    is_draw?: boolean;
    court_or_table?: string;
    notes?: string;
  },
) {
  return apiFetch<MatchPublic>(`/api/v1/matches/${matchId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchOfflineBundle(slug: string) {
  return apiFetch<OfflineBundle>(`/api/v1/festivals/${encodeURIComponent(slug)}/offline-bundle/`);
}

export async function fetchCasualMatches(game?: string) {
  const qs = game ? `?game=${encodeURIComponent(game)}` : "";
  return apiFetch<MatchPublic[]>(`/api/v1/casual/matches/${qs}`);
}

export async function createCasualMatchApi(payload: {
  game_preset: string;
  opponent_member_id?: string | null;
  opponent_name?: string;
  score_payload?: Record<string, unknown>;
  winner_side?: string;
  status?: string;
  notes?: string;
}) {
  return apiFetch<MatchPublic>("/api/v1/casual/matches/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchWorkAssignments() {
  return apiFetch<WorkAssignmentsResponse>("/api/v1/work/assignments/");
}
