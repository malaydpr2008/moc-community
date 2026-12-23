/** Typed API wrappers over @moc-community/api-client for Slice 03 Events, Fixtures & Casual. */

import {
  apiFetch,
  type ActivityModule,
  type BracketLockedError,
  type BracketTemplate,
  type BulkEntryResult,
  type CallingQueueConfig,
  type CallingQueueResponse,
  type CategoryFormatEnum,
  type CombineCategoriesResult,
  type DirectPodiumHeat,
  type DirectPodiumHeatAdvance,
  type DirectPodiumHeatCreateOrGenerate,
  type DirectPodiumHeatListResponse,
  type JoinCheck,
  type MyEntry,
  type MemberMedals,
  type EventDashboard,
  type SetupResult,
  type DrawState,
  type DrawTemplateList,
  type CategoryCulturalResults,
  type CategoryWinners,
  type CategoryDetail,
  type EventInfo,
  type EventNotice,
  type EventNoticeList,
  type EventCategory,
  type EventRegistrationPublic,
  type FestivalDetail,
  type FestivalList,
  type FestivalSections,
  type FollowState,
  type GameRanking,
  type HomePayload,
  type JudgeScore,
  type LastingTeam,
  type JudgeSheetResponse,
  type LiveFeed,
  type MatchLive,
  type MatchPublic,
  type ScoringHold,
  type EventAward,
  type EventAwardsPage,
  type InningsFigures,
  type OfflineBundle,
  type PairEntryResult,
  type PaperworkDocTypeEnum,
  type PaperworkPackResponse,
  type PatchedDirectPodiumHeatUpdate,
  type PerformanceEntry,
  type PerformanceStageStatus,
  type PerformanceStageStatusResponse,
  type PopulateLineupResponse,
  type PushKey,
  type QuickPodiumPlaceInput,
  type QuickPodiumResponse,
  type Rankings,
  type SiteSettings,
  type StandingsRow,
  type TeamGame,
  type StarterResult,
  type TeamList,
  type TeamPerson,
  type TeamEntryState,
  type EntryTeam,
  type WorkAssignmentsResponse,
} from "@moc-community/api-client";
import type { CategoryModuleDimension, CategoryModuleItem, LibraryItem } from "@/lib/library";

// --- Spec 011 / 022: the library (activities, category modules, event types) ----------------

export type LibraryKind = "activities" | "divisions" | "event-types" | "category-modules";

export async function fetchLibrary<T = LibraryItem>(kind: LibraryKind, all = false) {
  return apiFetch<T[]>(`/api/v1/library/${kind}/${all ? "?all=1" : ""}`);
}
export async function fetchCategoryModules(dimension?: CategoryModuleDimension, all = false) {
  const qs = new URLSearchParams();
  if (all) qs.set("all", "1");
  if (dimension) qs.set("dimension", dimension);
  const tail = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<CategoryModuleItem[]>(`/api/v1/library/category-modules/${tail}`);
}
export async function createLibraryItem<T = LibraryItem>(kind: LibraryKind, change: Record<string, unknown>) {
  return apiFetch<T>(`/api/v1/library/${kind}/`, {
    method: "POST",
    body: JSON.stringify(change),
  });
}
export async function updateLibraryItem<T = LibraryItem>(
  kind: LibraryKind,
  id: string,
  change: Record<string, unknown>,
) {
  return apiFetch<T>(`/api/v1/library/${kind}/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(change),
  });
}
export async function deleteLibraryItem(kind: LibraryKind, id: string) {
  return apiFetch<null>(`/api/v1/library/${kind}/${id}/`, { method: "DELETE" });
}
export async function loadLibraryStarter() {
  return apiFetch<StarterResult>("/api/v1/library/starter/", { method: "POST" });
}

export async function fetchFestivals(includeDrafts = false) {
  const qs = includeDrafts ? "?include_drafts=true" : "";
  return apiFetch<FestivalList[]>(`/api/v1/festivals/${qs}`);
}

export async function createFestival(payload: {
  title: string;
  title_hi?: string;
  description_hi?: string;
  event_type_id?: string | null;
  setup_step?: number;
  venue_hi?: string;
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
    title_hi: string;
    description: string;
    description_hi: string;
    venue_hi: string;
    setup_step: number;
    start_date: string | null;
    end_date: string | null;
    venue: string;
    is_published: boolean;
    status: string;
    who_can_join: "MEMBERS" | "STAFF";
    public_intake_open: boolean;
    event_type_id: string | null;
    entries_open_at: string | null;
    entries_close_at: string | null;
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
    activity_type_id?: string;
    name?: string;
    name_hi?: string;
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

/** Spec 021: remove a game added by mistake (refused once a match was played). */
export async function deleteModule(moduleId: string) {
  return apiFetch<null>(`/api/v1/modules/${moduleId}/`, { method: "DELETE" });
}

/** Spec 021: delete a match added by mistake (not started, not part of a drawn bracket). */
export async function deleteMatch(matchId: string) {
  return apiFetch<null>(`/api/v1/matches/${matchId}/`, { method: "DELETE" });
}

export async function updateModule(
  moduleId: string,
  payload: {
    name?: string;
    name_hi?: string;
    template_config?: Record<string, unknown>;
    rules_summary?: string;
    rules_summary_hi?: string;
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
    name_hi?: string;
    entry_type: string;
    format: string;
    age_group_filter?: string;
    gender_filter?: string;
    division_id?: string | null;
    max_participants?: number | null;
    registration_open?: boolean;
  },
) {
  return apiFetch<EventCategory>(`/api/v1/modules/${moduleId}/categories/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateCategory(
  categoryId: string,
  payload: Partial<{
    name: string;
    name_hi: string;
    format: CategoryFormatEnum;
    registration_open: boolean;
    division_id: string | null;
    max_participants: number | null;
    squad_min: number | null;
    squad_max: number | null;
    playing: number | null;
  }>,
) {
  return apiFetch<EventCategory>(`/api/v1/categories/${categoryId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteCategory(categoryId: string) {
  return apiFetch<null>(`/api/v1/categories/${categoryId}/`, { method: "DELETE" });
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
    performance_title?: string;
    status?: string;
    notes?: string;
    custom_responses?: Record<string, string>;
    rules_declaration_accepted?: boolean;
  },
) {
  return apiFetch<EventRegistrationPublic>(`/api/v1/categories/${categoryId}/registrations/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Spec 011 Part B: what the Join button says for me in this group. */
export async function fetchJoinCheck(categoryId: string) {
  return apiFetch<JoinCheck>(`/api/v1/categories/${categoryId}/join/`);
}

/** Spec 011 Part D: the event's activities are the ticked library ones. */
export async function setEventActivities(slug: string, activityTypeIds: string[]) {
  return apiFetch<SetupResult>(`/api/v1/festivals/${encodeURIComponent(slug)}/library-activities/`, {
    method: "PUT",
    body: JSON.stringify({ activity_type_ids: activityTypeIds }),
  });
}

/** Spec 011 Part D: an activity's groups are the ticked library groups. */
export async function setActivityGroups(moduleId: string, divisionIds: string[]) {
  return apiFetch<SetupResult>(`/api/v1/modules/${moduleId}/library-groups/`, {
    method: "PUT",
    body: JSON.stringify({ division_ids: divisionIds }),
  });
}

/** Spec 022 US1: create game lists from selected Play format × Group × Age tier combinations. */
export async function combineModuleCategories(
  moduleId: string,
  combinations: Array<{
    format_id?: string | null;
    group_id?: string | null;
    age_tier_id?: string | null;
    name?: string;
    name_hi?: string;
    format?: "MANUAL" | "KNOCKOUT" | "ROUND_ROBIN" | "GROUPS_KNOCKOUT";
  }>,
) {
  return apiFetch<CombineCategoriesResult>(`/api/v1/modules/${moduleId}/combine-categories/`, {
    method: "POST",
    body: JSON.stringify({ combinations }),
  });
}

/** Spec 022 US2: add a Doubles pair (two members/guests or quick pair label). */
export async function createCategoryPair(
  categoryId: string,
  payload: {
    member_a_id?: string | null;
    guest_a_name?: string;
    member_b_id?: string | null;
    guest_b_name?: string;
    pair_name?: string;
    needs_partner?: boolean;
    requested_partner_name?: string;
  },
) {
  return apiFetch<PairEntryResult>(`/api/v1/categories/${categoryId}/pairs/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Spec 022 US2 / Spec 028 FR-002: remove an entry from a game list (409 bracket_locked or payment_exists). */
export async function deleteRegistration(registrationId: string) {
  return apiFetch<BracketLockedError | null>(`/api/v1/registrations/${registrationId}/`, {
    method: "DELETE",
  });
}

/** Spec 022 FR-006 / Spec 030 US2: read, save, or clear explicit 1st/2nd/3rd quick podium winners. */
export async function fetchCategoryPodium(categoryId: string) {
  return apiFetch<QuickPodiumResponse>(`/api/v1/categories/${categoryId}/podium/`);
}

export async function saveCategoryPodium(
  categoryId: string,
  places: Array<{ rank: 1 | 2 | 3; registration_id: string; result_note?: string }>,
  publish = true,
  overrideNotLive = false,
) {
  const normalized: QuickPodiumPlaceInput[] = places.map((p) => ({
    rank: p.rank,
    registration_id: p.registration_id,
    result_note: (p.result_note ?? "").trim(),
  }));
  return apiFetch<QuickPodiumResponse>(`/api/v1/categories/${categoryId}/podium/`, {
    method: "PUT",
    body: JSON.stringify({
      places: normalized,
      publish,
      override_not_live: overrideNotLive,
    }),
  });
}

export async function clearCategoryPodium(
  categoryId: string,
  opts?: { overrideNotLive?: boolean },
) {
  const qs = opts?.overrideNotLive ? "?override_not_live=true" : "";
  return apiFetch<null>(`/api/v1/categories/${categoryId}/podium/${qs}`, { method: "DELETE" });
}

// --- Spec 030 US2: Mass-Start / Multi-Heat Direct Podium Scoring -----------------------------

export async function listCategoryPodiumHeats(categoryId: string) {
  return apiFetch<DirectPodiumHeatListResponse>(
    `/api/v1/categories/${categoryId}/heats/`,
  );
}

export type DirectPodiumHeatCreateOrGeneratePayload =
  Partial<DirectPodiumHeatCreateOrGenerate> & {
    action: DirectPodiumHeatCreateOrGenerate["action"];
  };

export async function createOrGenerateCategoryPodiumHeats(
  categoryId: string,
  payload: DirectPodiumHeatCreateOrGeneratePayload,
) {
  return apiFetch<DirectPodiumHeatListResponse>(
    `/api/v1/categories/${categoryId}/heats/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function updateDirectPodiumHeat(
  heatId: string,
  payload: Partial<PatchedDirectPodiumHeatUpdate>,
) {
  return apiFetch<DirectPodiumHeat>(`/api/v1/podium-heats/${heatId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteDirectPodiumHeat(
  heatId: string,
  opts?: { overrideNotLive?: boolean },
) {
  const qs = opts?.overrideNotLive ? "?override_not_live=true" : "";
  return apiFetch<null>(`/api/v1/podium-heats/${heatId}/${qs}`, {
    method: "DELETE",
  });
}

export async function advanceCategoryPodiumHeats(
  categoryId: string,
  payload: Partial<DirectPodiumHeatAdvance> & { from_round_number: number },
) {
  return apiFetch<DirectPodiumHeatListResponse>(
    `/api/v1/categories/${categoryId}/heats/advance/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/** Spec 011 Part D: the event's jobs in order. */
export async function fetchEventDashboard(slug: string) {
  return apiFetch<EventDashboard>(`/api/v1/festivals/${encodeURIComponent(slug)}/dashboard/`);
}

/** Spec 011 Part C: a member's medals (name, photo and places only). */
export async function fetchMemberMedals(memberId: string) {
  return apiFetch<MemberMedals>(`/api/v1/members/${memberId}/medals/`);
}

/** Spec 018 Part D: figures from full scorecards; 204 (data null) when there are none. */
export async function fetchMemberInningsFigures(memberId: string) {
  return apiFetch<InningsFigures>(`/api/v1/members/${memberId}/innings-figures/`);
}

export async function fetchEventAwards(slug: string) {
  return apiFetch<EventAwardsPage>(`/api/v1/festivals/${encodeURIComponent(slug)}/awards/`);
}

export type AwardInput = Partial<Omit<EventAward, "id" | "winner_name" | "winner_name_hi">>;

export async function createEventAward(slug: string, body: AwardInput) {
  return apiFetch<EventAward>(`/api/v1/festivals/${encodeURIComponent(slug)}/awards/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function updateEventAward(id: string, body: AwardInput) {
  return apiFetch<EventAward>(`/api/v1/awards/${id}/`, { method: "PATCH", body: JSON.stringify(body) });
}

export async function deleteEventAward(id: string) {
  return apiFetch<null>(`/api/v1/awards/${id}/`, { method: "DELETE" });
}

/** Spec 011 Part B: the groups I am entered in. */
export async function fetchMyEntries() {
  return apiFetch<MyEntry[]>("/api/v1/me/entries/");
}

/** Spec 021: enter many people into a singles group at once. */
export async function enterManyPeople(categoryId: string, memberIds: string[]) {
  return apiFetch<BulkEntryResult>(`/api/v1/categories/${categoryId}/registrations/bulk/`, {
    method: "POST",
    body: JSON.stringify({ member_ids: memberIds }),
  });
}

export async function updateRegistration(
  registrationId: string,
  payload: {
    status?: string;
    seed_number?: number | null;
    performance_title?: string;
    team_name?: string;
    teammates?: Array<{ member_id?: string | null; guest_name?: string; role_label?: string }>;
    notes?: string;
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

/** Spec 018: hold the scorecard while entering it; 409 names who already holds it. */
export async function takeMatchScoring(matchId: string, takeOver = false) {
  return apiFetch<ScoringHold>(`/api/v1/matches/${matchId}/scoring/`, {
    method: "POST",
    body: JSON.stringify({ take_over: takeOver }),
  });
}

export async function releaseMatchScoring(matchId: string) {
  return apiFetch<null>(`/api/v1/matches/${matchId}/scoring/`, { method: "DELETE" });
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

// Slice 04: Cultural Lineup, Judge Rubric & Winner Publication APIs

export async function fetchCategoryPerformances(categoryId: string) {
  return apiFetch<PerformanceEntry[]>(`/api/v1/categories/${categoryId}/performances/`);
}

export async function createCategoryPerformance(
  categoryId: string,
  payload: {
    id?: string;
    registration_id: string;
    title_or_topic?: string;
    order_number?: number;
    status?: string;
    award_label?: string;
    remarks?: string;
  },
) {
  return apiFetch<PerformanceEntry>(`/api/v1/categories/${categoryId}/performances/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function populateCategoryLineupApi(categoryId: string) {
  return apiFetch<PopulateLineupResponse>(`/api/v1/categories/${categoryId}/populate-lineup/`, {
    method: "POST",
  });
}

export async function updatePerformanceEntryApi(
  entryId: string,
  payload: {
    title_or_topic?: string;
    order_number?: number;
    status?: string;
    award_label?: string;
    remarks?: string;
  },
) {
  return apiFetch<PerformanceEntry>(`/api/v1/performances/${entryId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deletePerformanceEntryApi(entryId: string) {
  return apiFetch<null>(`/api/v1/performances/${entryId}/`, {
    method: "DELETE",
  });
}

// --- Spec 030 US3: Locked Stage Calling Queue & Backstage Stepping ---------------------------

export async function configureCategoryCallingQueue(
  categoryId: string,
  payload: CallingQueueConfig,
) {
  return apiFetch<CallingQueueResponse>(
    `/api/v1/categories/${categoryId}/calling-queue/`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    },
  );
}

export async function updatePerformanceStageStatus(
  entryId: string,
  payload: Partial<PerformanceStageStatus> & {
    status: PerformanceStageStatus["status"];
  },
) {
  return apiFetch<PerformanceStageStatusResponse>(
    `/api/v1/performances/${entryId}/stage-status/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function fetchCategoryJudgeSheet(categoryId: string) {
  return apiFetch<JudgeSheetResponse>(`/api/v1/categories/${categoryId}/judge-sheet/`);
}

export async function upsertJudgeScoreApi(
  entryId: string,
  payload: {
    id?: string;
    criterion_scores: Record<string, number>;
    comment?: string;
    is_submitted: boolean;
  },
) {
  return apiFetch<JudgeScore>(`/api/v1/performances/${entryId}/judge-score/`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function fetchCategoryCulturalResults(categoryId: string) {
  return apiFetch<CategoryCulturalResults>(`/api/v1/categories/${categoryId}/cultural-results/`);
}

export async function publishCategoryWinnersApi(
  categoryId: string,
  rankings: Array<{
    entry_id: string;
    final_rank?: number | null;
    award_label?: string;
    remarks?: string;
  }>,
) {
  return apiFetch<CategoryCulturalResults>(`/api/v1/categories/${categoryId}/publish-winners/`, {
    method: "POST",
    body: JSON.stringify({ rankings }),
  });
}

export async function unpublishCategoryWinnersApi(categoryId: string) {
  return apiFetch<{ winners_published: boolean }>(
    `/api/v1/categories/${categoryId}/unpublish-winners/`,
    {
      method: "POST",
    },
  );
}

// Spec 015: the site layout's public reads and the current-event switch.

export async function fetchHome() {
  return apiFetch<HomePayload>("/api/v1/home/");
}

export async function fetchFestivalSections(slug: string) {
  return apiFetch<FestivalSections>(`/api/v1/festivals/${encodeURIComponent(slug)}/sections/`);
}

export async function fetchFestivalWinners(slug: string) {
  return apiFetch<CategoryWinners[]>(`/api/v1/festivals/${encodeURIComponent(slug)}/winners/`);
}

export async function updateFestivalForm(slug: string, payload: FormData) {
  return apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, {
    method: "PATCH",
    body: payload,
  });
}

export async function makeFestivalCurrent(slug: string, isCurrent: boolean) {
  return apiFetch<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/make-current/`, {
    method: "POST",
    body: JSON.stringify({ is_current: isCurrent }),
  });
}

export async function fetchRankings(year?: number) {
  return apiFetch<Rankings>(`/api/v1/stats/rankings/${year ? `?year=${year}` : ""}`);
}

export async function fetchGameRanking(moduleSlug: string, year?: number) {
  return apiFetch<GameRanking>(
    `/api/v1/stats/rankings/${encodeURIComponent(moduleSlug)}/${year ? `?year=${year}` : ""}`,
  );
}

export async function fetchSiteSettings() {
  return apiFetch<SiteSettings>("/api/v1/site/");
}

export async function updateSiteSettings(payload: FormData) {
  return apiFetch<SiteSettings>("/api/v1/site/", { method: "PATCH", body: payload });
}

// ---- Spec 019: live hub ----

/** Spec 031 Part D: one live match's score; `{version, unchanged: true}` when `version` is current. */
export async function fetchMatchLive(matchId: string, version?: string) {
  const query = version ? `?v=${encodeURIComponent(version)}` : "";
  return apiFetch<MatchLive>(`/api/v1/matches/${encodeURIComponent(matchId)}/live/${query}`);
}

export async function fetchLiveFeed(slug: string, version?: string) {
  const query = version ? `?v=${encodeURIComponent(version)}` : "";
  return apiFetch<LiveFeed>(`/api/v1/festivals/${encodeURIComponent(slug)}/live/${query}`);
}

export async function fetchNotices(slug: string) {
  return apiFetch<EventNoticeList>(`/api/v1/festivals/${encodeURIComponent(slug)}/notices/`);
}

export interface NoticePayload {
  text: string;
  text_hi: string;
  important: boolean;
  module_id: string | null;
}

export async function createNotice(slug: string, payload: NoticePayload) {
  return apiFetch<EventNotice>(`/api/v1/festivals/${encodeURIComponent(slug)}/notices/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateNotice(noticeId: string, payload: Partial<NoticePayload>) {
  return apiFetch<EventNotice>(`/api/v1/notices/${noticeId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function removeNotice(noticeId: string) {
  return apiFetch<null>(`/api/v1/notices/${noticeId}/`, { method: "DELETE" });
}

/** Spec 019 US3: an Organizer moves a match to another time or place from the schedule. */
export async function moveMatch(
  matchId: string,
  payload: { scheduled_at: string | null; court_or_table: string },
) {
  return apiFetch<MatchPublic>(`/api/v1/matches/${matchId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

/** Spec 019 US7: the event's info desk. */
export async function fetchFestivalInfo(slug: string) {
  return apiFetch<EventInfo>(`/api/v1/festivals/${encodeURIComponent(slug)}/info/`);
}

export async function saveFestivalInfo(slug: string, payload: Omit<EventInfo, "can_edit">) {
  return apiFetch<EventInfo>(`/api/v1/festivals/${encodeURIComponent(slug)}/info/`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function fetchFollows(slug: string, deviceIds: string[], deviceMatches: string[] = []) {
  const asked = [
    deviceIds.length ? `ids=${deviceIds.join(",")}` : "",
    deviceMatches.length ? `matches=${deviceMatches.join(",")}` : "",
  ].filter(Boolean);
  const qs = asked.length ? `?${asked.join("&")}` : "";
  return apiFetch<FollowState>(`/api/v1/festivals/${encodeURIComponent(slug)}/follows/${qs}`);
}

export async function changeFollows(
  slug: string,
  change: { add?: string[]; remove?: string[]; add_matches?: string[]; remove_matches?: string[] },
) {
  return apiFetch<FollowState>(`/api/v1/festivals/${encodeURIComponent(slug)}/follows/`, {
    method: "POST",
    body: JSON.stringify(change),
  });
}

export async function fetchPushKey() {
  return apiFetch<PushKey>("/api/v1/push/key/");
}

export async function subscribePush(payload: {
  festival: string;
  endpoint: string;
  keys: { p256dh: string; auth: string };
  language: "en" | "hi";
  follows: string[];
  matches: string[];
}) {
  return apiFetch<{ ok: boolean }>("/api/v1/push/subscribe/", { method: "POST", body: JSON.stringify(payload) });
}

export async function unsubscribePush(payload: { festival: string; endpoint: string }) {
  return apiFetch<{ ok: boolean }>("/api/v1/push/unsubscribe/", { method: "POST", body: JSON.stringify(payload) });
}

// --- Spec 012: draws ---------------------------------------------------------------------------

const drawUrl = (categoryId: string, action = "") =>
  `/api/v1/categories/${categoryId}/draw/${action ? `${action}/` : ""}`;

export async function fetchDrawTemplates(categoryId: string) {
  return apiFetch<DrawTemplateList>(drawUrl(categoryId, "templates"));
}

export async function fetchDraw(categoryId: string) {
  return apiFetch<DrawState>(drawUrl(categoryId));
}

export async function startDraw(categoryId: string, templateId: string) {
  return apiFetch<DrawState>(drawUrl(categoryId), {
    method: "POST",
    body: JSON.stringify({ template_id: templateId }),
  });
}

export async function saveDraw(categoryId: string, slots: Array<string | null>, version: number) {
  return apiFetch<DrawState>(drawUrl(categoryId), {
    method: "PATCH",
    body: JSON.stringify({ slots, version }),
  });
}

export async function drawAction(
  categoryId: string,
  action: "fill" | "lock" | "unlock" | "swap" | "quick" | "advance",
  body?: Record<string, unknown>,
) {
  return apiFetch<DrawState>(drawUrl(categoryId, action), {
    method: "POST",
    body: body ? JSON.stringify(body) : undefined,
  });
}

// --- Spec 012 Part D: the Admin's bracket templates ------------------------------------------

export type BracketTemplateChange = Partial<
  Pick<
    BracketTemplate,
    | "name"
    | "name_hi"
    | "active"
    | "places"
    | "min_entries"
    | "max_entries"
    | "third_place"
    | "groups"
    | "advance"
    | "round_names"
  >
>;

export async function fetchBracketTemplates() {
  return apiFetch<BracketTemplate[]>("/api/v1/bracket-templates/");
}

export async function copyBracketTemplate(copyFrom: string) {
  return apiFetch<BracketTemplate>("/api/v1/bracket-templates/", {
    method: "POST",
    body: JSON.stringify({ copy_from: copyFrom }),
  });
}

export async function updateBracketTemplate(id: string, change: BracketTemplateChange) {
  return apiFetch<BracketTemplate>(`/api/v1/bracket-templates/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(change),
  });
}

export async function deleteBracketTemplate(id: string) {
  return apiFetch<BracketTemplate | null>(`/api/v1/bracket-templates/${id}/`, {
    method: "DELETE",
  });
}

// --- Spec 017: teams -------------------------------------------------------------------------

export type TeamRoleInput = { code?: string; en: string; hi: string; one?: boolean };
export type TeamGameChange = {
  name?: string;
  name_hi?: string;
  roles?: TeamRoleInput[];
  playing?: number;
  squad_max?: number;
  active?: boolean;
};
export type TeamChange = {
  game_id?: string;
  name?: string;
  name_hi?: string;
  short_name?: string;
  colour?: string;
  area?: string;
  active?: boolean;
};

const json = (method: string, body: unknown) => ({ method, body: JSON.stringify(body) });

export async function fetchTeamGames() {
  return apiFetch<TeamGame[]>("/api/v1/team-games/");
}
export async function createTeamGame(change: TeamGameChange) {
  return apiFetch<TeamGame>("/api/v1/team-games/", json("POST", change));
}
export async function updateTeamGame(id: string, change: TeamGameChange) {
  return apiFetch<TeamGame>(`/api/v1/team-games/${id}/`, json("PATCH", change));
}
export async function deleteTeamGame(id: string) {
  return apiFetch<TeamGame | null>(`/api/v1/team-games/${id}/`, { method: "DELETE" });
}
export async function fetchTeams() {
  return apiFetch<TeamList>("/api/v1/teams/");
}
export async function createTeam(change: TeamChange) {
  return apiFetch<LastingTeam>("/api/v1/teams/", json("POST", change));
}
export async function fetchTeam(id: string) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/`);
}
export async function updateTeam(id: string, change: TeamChange) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/`, json("PATCH", change));
}
export async function deleteTeam(id: string) {
  return apiFetch<null>(`/api/v1/teams/${id}/`, { method: "DELETE" });
}
export async function uploadTeamLogo(id: string, file: File) {
  const body = new FormData();
  body.append("logo", file);
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/logo/`, { method: "POST", body });
}
export async function setTeamManager(id: string, memberId: string | null) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/manager/`, json("PUT", { member_id: memberId }));
}
export async function searchTeamPeople(id: string, q: string) {
  return apiFetch<TeamPerson[]>(`/api/v1/teams/${id}/people/?q=${encodeURIComponent(q)}`);
}
export async function addTeamPlayer(id: string, who: { member_id?: string; name?: string }) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/players/`, json("POST", who));
}
export async function setTeamPlayerRoles(id: string, playerId: string, roles: string[]) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/players/${playerId}/`, json("PATCH", { roles }));
}
export async function removeTeamPlayer(id: string, playerId: string) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/players/${playerId}/`, { method: "DELETE" });
}
export async function bringBackTeamPlayer(id: string, playerId: string) {
  return apiFetch<LastingTeam>(`/api/v1/teams/${id}/players/${playerId}/back/`, { method: "POST" });
}

export async function fetchTeamEntries(categoryId: string) {
  return apiFetch<TeamEntryState>(`/api/v1/categories/${categoryId}/team-entry/`);
}
/** Spec 031: team pages for the group's imported team entries, so players can be added. */
export async function linkImportedTeams(categoryId: string, gameId: string) {
  return apiFetch<TeamEntryState>(
    `/api/v1/categories/${categoryId}/team-entry/link/`,
    json("POST", { game_id: gameId }),
  );
}
/** Spec 031: add one player to a team entry by name (a card is made) or by member card. */
export async function addEntryPlayer(registrationId: string, who: { member_id?: string; name?: string }) {
  return apiFetch<EntryTeam>(`/api/v1/registrations/${registrationId}/squad/add/`, json("POST", who));
}
export async function enterTeam(
  categoryId: string,
  teamId: string,
  memberIds?: string[],
  extras: { custom_responses?: Record<string, string>; rules_declaration_accepted?: boolean } = {},
) {
  return apiFetch<EntryTeam>(
    `/api/v1/categories/${categoryId}/team-entry/`,
    json("POST", { team_id: teamId, member_ids: memberIds, ...extras }),
  );
}
export async function setEntrySquad(registrationId: string, players: Array<{ member_id: string; roles: string[] }>) {
  return apiFetch<EntryTeam>(`/api/v1/registrations/${registrationId}/squad/`, json("PUT", { players }));
}

// --- Spec 025: Festival Registration Excel Export, Template & Forgiving Import ----------------

export interface RegistrationImportWarning {
  code: string;
  detail: string;
  meta?: Record<string, unknown>;
}

export interface RegistrationImportProblem {
  code: string;
  detail: string;
  meta?: Record<string, unknown>;
}

export interface RegistrationImportMissingCategory {
  key: string;
  module_id: string;
  module_name: string;
  format_id: string;
  group_id: string;
  age_tier_id: string | null;
  proposed_name: string;
  proposed_name_hi: string;
  row_count: number;
}

export interface RegistrationImportRow {
  row_key: string;
  /** Rows with the same key are the same person. */
  person_key?: string;
  source_row: number;
  player_name: string;
  partner_name: string | null;
  split_from: string | null;
  activity_name: string;
  category_name: string;
  category_id: string | null;
  missing_category_key: string | null;
  member_action: "new" | "update" | "same" | "skip" | "problem";
  registration_action:
    | "new"
    | "update"
    | "same"
    | "looking_for_partner"
    | "pair_linked"
    | "skip"
    | "problem";
  status_target: string;
  parsed_age: number | null;
  parsed_dob: string | null;
  warnings: RegistrationImportWarning[];
  problems: RegistrationImportProblem[];
}

export interface RegistrationImportResult {
  columns: {
    matched: string[];
    tick_formats: string[];
    unknown: string[];
    ignored_sensitive: string[];
  };
  counts: {
    source_rows: number;
    expanded_entries: number;
    members_new: number;
    members_update: number;
    registrations_new: number;
    registrations_update: number;
    registrations_same: number;
    looking_for_partner: number;
    pairs_linked: number;
    warnings: number;
    problems: number;
  };
  missing_categories: RegistrationImportMissingCategory[];
  rows: RegistrationImportRow[];
  saved?: boolean;
  created_categories?: Array<{ id: string; name: string; name_hi: string }>;
}

export function festivalRegistrationsExportUrl(
  slug: string,
  mode: "public" | "staff",
  opts?: { categoryId?: string; moduleId?: string },
): string {
  const qs = new URLSearchParams({ mode });
  if (opts?.categoryId) qs.set("category", opts.categoryId);
  if (opts?.moduleId) qs.set("module", opts.moduleId);
  return `/api/v1/festivals/${encodeURIComponent(slug)}/exports/registrations.xlsx?${qs.toString()}`;
}

export function festivalRegistrationTemplateUrl(slug: string, moduleId?: string): string {
  const qs = new URLSearchParams();
  if (moduleId) qs.set("module", moduleId);
  const tail = qs.toString() ? `?${qs.toString()}` : "";
  return `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/template.xlsx${tail}`;
}

export async function previewFestivalRegistrationImport(
  slug: string,
  file: File,
  opts?: { moduleId?: string; onMatch?: "update" | "skip"; skipRowKeys?: string[] },
) {
  const form = new FormData();
  form.append("file", file);
  if (opts?.moduleId) form.append("module_id", opts.moduleId);
  if (opts?.onMatch) form.append("on_match", opts.onMatch);
  if (opts?.skipRowKeys && opts.skipRowKeys.length > 0) {
    form.append("skip_row_keys", JSON.stringify(opts.skipRowKeys));
  }
  return apiFetch<RegistrationImportResult>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/import/preview/`,
    {
      method: "POST",
      body: form,
    },
  );
}

export async function commitFestivalRegistrationImport(
  slug: string,
  file: File,
  opts?: {
    moduleId?: string;
    onMatch?: "update" | "skip";
    createMissingCategories?: boolean;
    overrideCap?: boolean;
    skipRowKeys?: string[];
  },
) {
  const form = new FormData();
  form.append("file", file);
  if (opts?.moduleId) form.append("module_id", opts.moduleId);
  if (opts?.onMatch) form.append("on_match", opts.onMatch);
  if (opts?.createMissingCategories !== undefined) {
    form.append("create_missing_categories", opts.createMissingCategories ? "true" : "false");
  }
  if (opts?.overrideCap !== undefined) {
    form.append("override_cap", opts.overrideCap ? "true" : "false");
  }
  if (opts?.skipRowKeys && opts.skipRowKeys.length > 0) {
    form.append("skip_row_keys", JSON.stringify(opts.skipRowKeys));
  }
  return apiFetch<RegistrationImportResult>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/import/commit/`,
    {
      method: "POST",
      body: form,
    },
  );
}

// --- Spec 030: One-Stop Offline Printable Tournament Paperwork Pack --------------------------

export interface PaperworkPackQuery {
  doc_type?: PaperworkDocTypeEnum;
  module_id?: string[];
  category_id?: string[];
  blank_count?: number;
  judge_copies?: number;
}

export async function fetchFestivalPaperworkPack(
  slug: string,
  query: PaperworkPackQuery = {},
) {
  const qs = new URLSearchParams();
  if (query.doc_type) qs.set("doc_type", query.doc_type);
  if (query.module_id) {
    for (const id of query.module_id) {
      if (id) qs.append("module_id", id);
    }
  }
  if (query.category_id) {
    for (const id of query.category_id) {
      if (id) qs.append("category_id", id);
    }
  }
  if (query.blank_count !== undefined) qs.set("blank_count", String(query.blank_count));
  if (query.judge_copies !== undefined) qs.set("judge_copies", String(query.judge_copies));
  const tail = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaperworkPackResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/paperwork-pack/${tail}`,
  );
}

