import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type HealthStatusResponse = components["schemas"]["HealthStatus"];
export type AuthSession = components["schemas"]["AuthSession"];
export type SelfMemberProfile = components["schemas"]["SelfMemberProfile"];
export type DirectoryMember = components["schemas"]["DirectoryMember"];
export type AdminMemberProfile = components["schemas"]["AdminMemberProfile"];
export type ScorerGuest = components["schemas"]["ScorerGuest"];
export type RoleAssignment = components["schemas"]["RoleAssignment"];
export type SyncPushResponse = components["schemas"]["SyncPushResponse"];
export type SyncPullResponse = components["schemas"]["SyncPullResponse"];
export type SyncConflict = components["schemas"]["SyncConflict"];
export type ActivityType = components["schemas"]["ActivityType"];
export type LibraryProblem = components["schemas"]["LibraryProblem"];
export type StarterResult = components["schemas"]["StarterResult"];
export type JoinCheck = components["schemas"]["JoinCheck"];
export type MyFamily = components["schemas"]["MyFamily"];
export type FittingCard = components["schemas"]["FittingCard"];
export type ClaimRelationEnum = components["schemas"]["ClaimRelationEnum"];
export type MyEntry = components["schemas"]["MyEntry"];
export type CategoryDivision = components["schemas"]["CategoryDivision"];
export type WinnersPage = components["schemas"]["WinnersPage"];
export type MemberMedals = components["schemas"]["MemberMedals"];
export type Medal = components["schemas"]["Medal"];
export type EventDashboard = components["schemas"]["EventDashboard"];
export type EventChange = components["schemas"]["EventChange"];
export type SetupResult = components["schemas"]["SetupResult"];
export type FestivalList = components["schemas"]["FestivalList"];
export type FestivalDetail = components["schemas"]["FestivalDetail"];
export type ActivityModule = components["schemas"]["ActivityModule"];
export type EventCategory = components["schemas"]["EventCategory"];
export type CategoryDetail = components["schemas"]["CategoryDetail"];
export type EventRegistrationPublic = components["schemas"]["EventRegistrationPublic"];
export type MatchPublic = components["schemas"]["MatchPublic"];
export type StandingsRow = components["schemas"]["StandingsRow"];
export type GroupStandings = components["schemas"]["GroupStandings"];
export type OfflineBundle = components["schemas"]["OfflineBundle"];
export type WorkAssignmentsResponse = components["schemas"]["WorkAssignmentsResponse"];
export type PerformanceEntry = components["schemas"]["PerformanceEntry"];
export type JudgeScore = components["schemas"]["JudgeScore"];
export type ScoringHold = components["schemas"]["ScoringHold"];
export type ScoringTake = components["schemas"]["ScoringTake"];
export type MatchScorecard = components["schemas"]["MatchScorecard"];
export type MatchLive = components["schemas"]["MatchLive"];
export type InningsFigures = components["schemas"]["InningsFigures"];
export type InningsLeaders = components["schemas"]["InningsLeaders"];
export type Leader = components["schemas"]["Leader"];
export type InningsStatsPage = components["schemas"]["InningsStatsPage"];
export type StatsEvent = components["schemas"]["StatsEvent"];
export type AwardSuggestion = components["schemas"]["AwardSuggestion"];
export type EventAward = components["schemas"]["EventAward"];
export type EventAwardsPage = components["schemas"]["EventAwardsPage"];
export type AwardPlayer = components["schemas"]["AwardPlayer"];
export type SiteSettings = components["schemas"]["SiteSettings"];
export type CurrentFestival = components["schemas"]["CurrentFestival"];
export type FestivalSections = components["schemas"]["FestivalSections"];
export type LiveCounts = components["schemas"]["LiveCounts"];
export type CategoryWinners = components["schemas"]["CategoryWinners"];
export type PodiumPlace = components["schemas"]["PodiumPlace"];
export type HomePayload = components["schemas"]["Home"];
export type Rankings = components["schemas"]["Rankings"];
export type GameRanking = components["schemas"]["GameRanking"];
export type RankingRow = components["schemas"]["RankingRow"];
// Spec 019: live hub
export type LiveFeed = components["schemas"]["LiveFeed"];
export type LiveItem = components["schemas"]["LiveItem"];
export type EventNotice = components["schemas"]["EventNotice"];
export type EventNoticeList = components["schemas"]["EventNoticeList"];
export type EventLiveCount = components["schemas"]["EventLiveCount"];
export type FestivalActivity = components["schemas"]["FestivalActivity"];
export type EventInfo = components["schemas"]["EventInfo"];
export type InfoPlace = components["schemas"]["InfoPlace"];
export type InfoQa = components["schemas"]["InfoQa"];
export type InfoContact = components["schemas"]["InfoContact"];
export type FollowState = components["schemas"]["FollowState"];
export type PushKey = components["schemas"]["PushKey"];
export type MemberImportResult = components["schemas"]["MemberImportResult"];
export type BulkEntryResult = components["schemas"]["BulkEntryResult"];
export type ImportEntry = components["schemas"]["ImportEntry"];
export type DrawState = components["schemas"]["DrawState"];
export type LevelSides = components["schemas"]["LevelSides"];
export type BracketTemplate = components["schemas"]["BracketTemplate"];
export type TeamGame = components["schemas"]["TeamGame"];
export type TeamRole = components["schemas"]["TeamRole"];
export type LastingTeam = components["schemas"]["LastingTeam"];
export type LastingTeamSummary = components["schemas"]["LastingTeamSummary"];
export type SquadPlayer = components["schemas"]["SquadPlayer"];
export type TeamList = components["schemas"]["TeamList"];
export type TeamPerson = components["schemas"]["TeamPerson"];
export type TeamEntryState = components["schemas"]["TeamEntryState"];
export type TeamsByNameResult = components["schemas"]["TeamsByNameResult"];
export type EntryTeam = components["schemas"]["EntryTeam"];
export type EntryPlayer = components["schemas"]["EntryPlayer"];
export type EntryMatch = components["schemas"]["EntryMatch"];
export type PublicTeam = components["schemas"]["PublicTeam"];
export type DrawInfo = components["schemas"]["Draw"];
export type DrawTemplateList = components["schemas"]["DrawTemplateList"];
export type DrawTemplateOption = components["schemas"]["DrawTemplateOption"];
// Spec 022: modular category lists and pairs
export type CombineCategoriesResult = components["schemas"]["CombineCategoriesResult"];
export type PairEntryResult = components["schemas"]["PairEntryResult"];
export type BracketLockedError = components["schemas"]["BracketLockedError"];
export type QuickPodiumResponse = components["schemas"]["QuickPodiumResponse"];
// Spec 023: event pre-registration intake, review, pairing & verification summary
export type IntakeOptions = components["schemas"]["IntakeOptions"];
export type IntakePerson = components["schemas"]["IntakePerson"];
export type IntakeReceipt = components["schemas"]["IntakeReceipt"];
// Spec 033: one line per person, and people who may be on the list twice
export type EventPeople = components["schemas"]["EventPeople"];
/** Spec 051: offers to help at an event. */
export type MyVolunteering = components["schemas"]["MyVolunteering"];
export type OfferHelp = components["schemas"]["OfferHelp"];
export type VolunteerList = components["schemas"]["VolunteerList"];
export type VolunteerPerson = components["schemas"]["VolunteerPerson"];
export type VolunteerTask = components["schemas"]["VolunteerTaskEnum"];
export type VolunteerDecision = components["schemas"]["DecideVolunteersDecisionEnum"];
export type NewsPost = components["schemas"]["NewsPost"];
/** One story as it opens: with all its photos and the facts of now. */
export type NewsRead = components["schemas"]["NewsRead"];
export type NewsFacts = components["schemas"]["NewsFacts"];
export type NewsPerson = components["schemas"]["NewsPerson"];
export type NewsPhoto = components["schemas"]["NewsPhoto"];
export type NewsPage = components["schemas"]["NewsPage"];
export type NewsGame = components["schemas"]["NewsGame"];
export type NewsDesk = components["schemas"]["NewsDesk"];
export type NewsDeskPost = components["schemas"]["NewsDeskPost"];
export type NewsWriting = components["schemas"]["NewsWriting"];
export type NewsSubject = components["schemas"]["NewsSubject"];
export type NewsStory = components["schemas"]["NewsStory"];
/** Heading and text, each in English and Hindi. */
export type NewsWord = components["schemas"]["NewsWordsEnum"];
export type PunchLine = components["schemas"]["PunchLine"];
export type NewsKind = components["schemas"]["NewsKindEnum"];
export type NewsDecision = components["schemas"]["NewsDecisionEnum"];
export type NewsPin = components["schemas"]["NewsPinEnum"];
export type NewsResult = components["schemas"]["NewsResultEnum"];
export type ControlBoard = components["schemas"]["ControlBoard"];
export type ControlPlace = components["schemas"]["ControlPlace"];
export type ControlItem = components["schemas"]["ControlItem"];
export type ControlNeed = components["schemas"]["ControlNeed"];
export type ControlGame = components["schemas"]["ControlGame"];
export type ControlMatch = components["schemas"]["ControlMatch"];
export type ControlMatches = components["schemas"]["ControlMatches"];
export type ControlStep = components["schemas"]["ControlStep"];
export type ControlLastStep = components["schemas"]["ControlLastStep"];
export type MatchStepKind = components["schemas"]["ControlStep"]["kind"];
export type ControlDone = components["schemas"]["ControlDone"];
export type ControlRights = components["schemas"]["ControlRights"];
export type ControlKind = components["schemas"]["ControlKindEnum"];
export type MatchPlayer = components["schemas"]["MatchPlayer"];
export type LateGroup = components["schemas"]["LateGroup"];
export type LatePlayer = components["schemas"]["LatePlayer"];
export type FoundPerson = components["schemas"]["FoundPerson"];
export type EventAdmin = components["schemas"]["EventAdmin"];
export type EventAdminTeam = components["schemas"]["EventAdminTeam"];
export type EventAdminArea = components["schemas"]["EventAdminAreaEnum"];
export type EventAdminDid = components["schemas"]["Did"];
export type VolunteerControl = components["schemas"]["VolunteerControlEnum"];
export type SwitchControls = components["schemas"]["SwitchControls"];
export type ControlResult = components["schemas"]["ControlResult"];
export type ChangeResult = components["schemas"]["ChangeResult"];
export type ChangedResult = components["schemas"]["ChangedResult"];
export type LaterMatch = components["schemas"]["LaterMatch"];
export type ImportUndone = components["schemas"]["ImportUndone"];
export type PastImport = components["schemas"]["PastImport"];
export type PastImportNumbers = components["schemas"]["PastImportNumbers"];
// Spec 076: import and export
export type FileCheck = components["schemas"]["FileCheck"];
export type FileSaved = components["schemas"]["FileSaved"];
export type FileGame = components["schemas"]["FileGame"];
export type FileGroup = components["schemas"]["FileGroup"];
export type FileTeam = components["schemas"]["FileTeam"];
export type FilePerson = components["schemas"]["FilePerson"];
export type FileQuestion = components["schemas"]["FileQuestion"];
export type FileChange = components["schemas"]["FileChange"];
export type FileNote = components["schemas"]["FileNote"];
export type FileLeft = components["schemas"]["FileLeft"];
export type EventPerson = components["schemas"]["EventPerson"];
export type MaybeSamePair = components["schemas"]["MaybeSamePair"];
export type PairDecision = components["schemas"]["PairDecision"];
export type CardsMade = components["schemas"]["CardsMade"];
export type Readiness = components["schemas"]["Readiness"];
export type ReadinessItem = components["schemas"]["ReadinessItem"];
export type HideEmptyGroups = components["schemas"]["HideEmptyGroups"];
export type BuildTeam = components["schemas"]["BuildTeam"];
export type TeamPlayerMatch = components["schemas"]["TeamPlayerMatch"];
export type IntakeStateEnum = components["schemas"]["IntakeStateEnum"];
export type RegistrationRequestStaff = components["schemas"]["RegistrationRequestStaff"];
export type FestivalRequestsResponse = components["schemas"]["FestivalRequestsResponse"];
export type VerificationSummary = components["schemas"]["VerificationSummary"];
// Spec 026: public participant sheet, edit suggestions, and community feedback
export type ParticipantSheetFestival = components["schemas"]["ParticipantSheetFestival"];
export type ParticipantSheetCounts = components["schemas"]["ParticipantSheetCounts"];
export type ParticipantSheetActivityFilter =
  components["schemas"]["ParticipantSheetActivityFilter"];
export type ParticipantSheetCategoryFilter =
  components["schemas"]["ParticipantSheetCategoryFilter"];
export type ParticipantSheetFilters = components["schemas"]["ParticipantSheetFilters"];
export type ParticipantSheetVillageOption = components["schemas"]["ParticipantSheetVillageOption"];
export type ParticipantSheetMemberPublic = components["schemas"]["ParticipantSheetMemberPublic"];
export type ParticipantSheetStaffFields = components["schemas"]["ParticipantSheetStaffFields"];
export type ParticipantSheetStaffMember = components["schemas"]["ParticipantSheetStaffMember"];
export type ParticipantSheetRow = components["schemas"]["ParticipantSheetRow"];
export type ParticipantSheetResponse = components["schemas"]["ParticipantSheetResponse"];
export type EditSuggestionStatusEnum = components["schemas"]["EditSuggestionStatusEnum"];
export type EditSuggestionCounts = components["schemas"]["EditSuggestionCounts"];
export type EditSuggestionApprove = components["schemas"]["EditSuggestionApprove"];
export type EditSuggestionReject = components["schemas"]["EditSuggestionReject"];
export type RegistrationEditSuggestionCreate =
  components["schemas"]["RegistrationEditSuggestionCreate"];
export type RegistrationEditSuggestionReceipt =
  components["schemas"]["RegistrationEditSuggestionReceipt"];
export type PartnerTargetSummary = components["schemas"]["PartnerTargetSummary"];
export type RegistrationEditSuggestionStaff =
  components["schemas"]["RegistrationEditSuggestionStaff"];
export type EditSuggestionListResponse = components["schemas"]["EditSuggestionListResponse"];
export type FeedbackTopicEnum = components["schemas"]["FeedbackTopicEnum"];
export type FeedbackStatusEnum = components["schemas"]["FeedbackStatusEnum"];
export type EventFeedbackCounts = components["schemas"]["EventFeedbackCounts"];
export type EventFeedbackNote = components["schemas"]["EventFeedbackNote"];
export type EventFeedbackListResponse = components["schemas"]["EventFeedbackListResponse"];
export type EventFeedbackCreate = components["schemas"]["EventFeedbackCreate"];
export type PatchedEventFeedbackUpdate = components["schemas"]["PatchedEventFeedbackUpdate"];
export type EventFeedbackReply = components["schemas"]["EventFeedbackReply"];
export type EventFeedbackModerate = components["schemas"]["EventFeedbackModerate"];
// Spec 027: "It's Me" claims, My Entries strip, payment receipts & Site Admin direct edit
export type ClaimActivity = components["schemas"]["ClaimActivity"];
export type MySheetEntry = components["schemas"]["MySheetEntry"];
export type MySheetClaim = components["schemas"]["MySheetClaim"];
export type MySheetEditSuggestion = components["schemas"]["MySheetEditSuggestion"];
export type MySheetStatusResponse = components["schemas"]["MySheetStatusResponse"];
export type IdentityClaimCreate = components["schemas"]["IdentityClaimCreate"];
export type IdentityClaimReceipt = components["schemas"]["IdentityClaimReceipt"];
export type IdentityClaimProfileSnapshot = components["schemas"]["IdentityClaimProfileSnapshot"];
export type IdentityClaimStaff = components["schemas"]["IdentityClaimStaff"];
export type IdentityClaimCounts = components["schemas"]["IdentityClaimCounts"];
export type IdentityClaimListResponse = components["schemas"]["IdentityClaimListResponse"];
export type IdentityClaimDecision = components["schemas"]["IdentityClaimDecision"];
export type PatchedAdminDirectEdit = components["schemas"]["PatchedAdminDirectEdit"];
export type EntryForm = components["schemas"]["EntryForm"];
export type EntryPersonForm = components["schemas"]["EntryPersonForm"];
export type AdminDirectEditResponse = components["schemas"]["AdminDirectEditResponse"];
// Spec 028 (US3): staggered deadlines, cap exemption, custom intake prompts & coordinators
export type IntakeFestivalOption = components["schemas"]["IntakeFestivalOption"];
export type IntakeModuleOption = components["schemas"]["IntakeModuleOption"];
export type IntakePromptChoiceOption = components["schemas"]["IntakePromptChoiceOption"];
export type IntakePromptOption = components["schemas"]["IntakePromptOption"];
export type IntakePromptOptionKindEnum = components["schemas"]["IntakePromptOptionKindEnum"];
export type PublicCoordinatorOption = components["schemas"]["PublicCoordinatorOption"];
export type PublicIntakeResponse = components["schemas"]["PublicIntakeResponse"];
export type StaffIntakeResponse = components["schemas"]["StaffIntakeResponse"];
// Spec 028 (US4): Community Talent Felicitation Nominations
export type TalentNominationStatusEnum = components["schemas"]["TalentNominationStatusEnum"];
export type TalentNominationReviewStatusEnum =
  components["schemas"]["TalentNominationReviewStatusEnum"];
export type NominationCategoryOption = components["schemas"]["NominationCategoryOption"];
export type TalentNominationOptions = components["schemas"]["TalentNominationOptions"];
export type TalentNominationReceipt = components["schemas"]["TalentNominationReceipt"];
export type TalentNominationCounts = components["schemas"]["TalentNominationCounts"];
export type TalentNominationStaffItem = components["schemas"]["TalentNominationStaffItem"];
export type TalentNominationListResponse = components["schemas"]["TalentNominationListResponse"];
export type TalentNominationReview = components["schemas"]["TalentNominationReview"];
export type TalentNominationPublishResponse =
  components["schemas"]["TalentNominationPublishResponse"];
// Spec 030: offline paperwork pack, direct podium & stage calling queue enums/types
export type CategoryFormatEnum = components["schemas"]["CategoryFormatEnum"];
export type PerformanceEntryStatusEnum = components["schemas"]["PerformanceEntryStatusEnum"];
export type DirectPodiumHeatStatusEnum = components["schemas"]["DirectPodiumHeatStatusEnum"];
export type PaperworkDocTypeEnum = components["schemas"]["PaperworkDocTypeEnum"];
export type PaperworkPackFestival = components["schemas"]["PaperworkPackFestival"];
export type PaperworkPackParticipant = components["schemas"]["PaperworkPackParticipant"];
export type PaperworkPackMatch = components["schemas"]["PaperworkPackMatch"];
export type PaperworkPackHeat = components["schemas"]["PaperworkPackHeat"];
export type PaperworkPackPodiumPlace = components["schemas"]["PaperworkPackPodiumPlace"];
export type PaperworkPackPerformance = components["schemas"]["PaperworkPackPerformance"];
export type PaperworkPackCategory = components["schemas"]["PaperworkPackCategory"];
export type PaperworkPackModule = components["schemas"]["PaperworkPackModule"];
export type PaperworkPackResponse = components["schemas"]["PaperworkPackResponse"];
// Spec 030 Phase 3: direct podium heats, pulls & extended quick podium writes
export type DirectPodiumHeat = components["schemas"]["DirectPodiumHeat"];
export type DirectPodiumHeatListResponse = components["schemas"]["DirectPodiumHeatListResponse"];
export type DirectPodiumHeatCreateOrGenerate =
  components["schemas"]["DirectPodiumHeatCreateOrGenerate"];
export type DirectPodiumHeatCreateOrGenerateActionEnum =
  components["schemas"]["DirectPodiumHeatCreateOrGenerateActionEnum"];
export type PatchedDirectPodiumHeatUpdate = components["schemas"]["PatchedDirectPodiumHeatUpdate"];
export type DirectPodiumHeatAdvance = components["schemas"]["DirectPodiumHeatAdvance"];
export type CategoryPodiumPull = components["schemas"]["CategoryPodiumPull"];
export type QuickPodiumPlaceInput = components["schemas"]["QuickPodiumPlaceInput"];
export type QuickPodiumWrite = components["schemas"]["QuickPodiumWrite"];
// Spec 030 Phase 4: stage calling queue & backstage status stepping
export type CleanUpPreview = components["schemas"]["CleanUpPreview"];
export type EmptyListsPreview = components["schemas"]["EmptyListsPreview"];
export type PracticeEvent = components["schemas"]["PracticeEvent"];
export type { paths, components };

export function getCsrfToken(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("csrftoken="));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : "";
}

export function createApiClient(baseUrl = "") {
  return createClient<paths>({ baseUrl });
}

/**
 * How long a request may take. A connection that hangs without an answer must end as "no internet":
 * otherwise a page waits forever, and a phone never sends the scores that queue up behind it.
 * Files (`FormData`) may take as long as they need.
 */
const READ_LIMIT_MS = 30_000;
const WRITE_LIMIT_MS = 60_000;

export async function apiFetch<T>(
  path: string,
  { limitMs, ...options }: RequestInit & { limitMs?: number } = {},
): Promise<{
  ok: boolean;
  status: number;
  data: T | null;
  error: string | null;
  errorBody?: Record<string, unknown> | null;
}> {
  const headers = new Headers(options.headers);
  const method = (options.method ?? "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf) headers.set("X-CSRFToken", csrf);
    if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
  }

  const stop = new AbortController();
  const limit = limitMs ?? (method === "GET" ? READ_LIMIT_MS : WRITE_LIMIT_MS);
  const timer =
    options.body instanceof FormData && !limitMs ? undefined : setTimeout(() => stop.abort(), limit);
  const outer = options.signal;
  const onOuter = () => stop.abort(outer?.reason);
  if (outer?.aborted) onOuter();
  outer?.addEventListener("abort", onOuter);

  let res: Response;
  let text = "";
  try {
    res = await fetch(path, { ...options, credentials: "include", headers, signal: stop.signal });
    // An answer that breaks off halfway fails here, like no answer. It must not look like an empty one.
    if (res.status !== 204) text = await res.text();
  } catch (error) {
    if (outer?.aborted) throw error;
    // No internet, or no answer in time. An ordinary "no", so that a page can say so and its
    // buttons work again, instead of an error that nobody catches.
    return { ok: false, status: 0, data: null, error: "offline", errorBody: null };
  } finally {
    clearTimeout(timer);
    outer?.removeEventListener("abort", onOuter);
  }

  if (res.status === 204) {
    return { ok: true, status: 204, data: null, error: null, errorBody: null };
  }

  let body: unknown = null;
  try {
    body = JSON.parse(text);
  } catch {
    body = null;
  }

  if (!res.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : body && typeof body === "object"
          ? Object.values(body as Record<string, unknown>)
              .flat()
              .join(" ")
          : `Request failed (${res.status})`;
    const errorBody =
      body && typeof body === "object" ? (body as Record<string, unknown>) : null;
    return { ok: false, status: res.status, data: null, error: detail, errorBody };
  }

  return { ok: true, status: res.status, data: body as T, error: null, errorBody: null };
}
/** Spec 055: one match has one scorer. */
export type MatchScorers = components["schemas"]["MatchScorers"];
export type Scorer = components["schemas"]["Scorer"];
export type ScorerChoice = components["schemas"]["ScorerChoice"];
export type GiveMatch = components["schemas"]["GiveMatch"];
export type MatchToScore = components["schemas"]["MatchToScore"];
export type MyScoring = components["schemas"]["MyScoring"];
export type OpenScoring = components["schemas"]["OpenScoring"];
export type MatchByCode = components["schemas"]["MatchByCode"];
export type WhichMatch = components["schemas"]["WhichMatch"];
export type VolunteerRecord = components["schemas"]["VolunteerRecord"];

/** Spec 056: the bell of a member, and the rights a site admin gives. */
export type MyAlert = components["schemas"]["MyAlert"];
export type MyAlerts = components["schemas"]["MyAlerts"];
export type AccessList = components["schemas"]["AccessList"];
export type PersonAccess = components["schemas"]["PersonAccess"];
export type PersonScoring = components["schemas"]["PersonScoring"];
export type MatchForPerson = components["schemas"]["MatchForPerson"];
export type PersonRight = components["schemas"]["PersonRightEnum"];
export type SwitchRight = components["schemas"]["SwitchRight"];

/** Spec 041: courts, minutes and hours give a schedule in which nobody is needed twice. */
export type DayPlan = components["schemas"]["DayPlan"];
export type PlanClash = components["schemas"]["PlanClash"];
export type PlanDay = components["schemas"]["PlanDay"];
export type PlanGame = components["schemas"]["PlanGame"];
export type PlanGameSettings = components["schemas"]["PlanGameSettings"];
export type PlanSettings = components["schemas"]["PlanSettings"];
export type PlanWhat = components["schemas"]["PlanWhat"];
export type StageProgramme = components["schemas"]["StageProgramme"];
export type StageEntry = components["schemas"]["StageEntry"];
export type StageTap = components["schemas"]["StageTap"];
export type PersonPhotos = components["schemas"]["PersonPhotos"];
export type EntryPhotos = components["schemas"]["EntryPhotos"];
export type EntryPhoto = components["schemas"]["EntryPhoto"];
export type PhotoDesk = components["schemas"]["PhotoDesk"];
export type PhotoDeskRow = components["schemas"]["PhotoDeskRow"];
export type PhotoDecision = components["schemas"]["PhotoDecisionEnum"];
export type PhotoStopKind = components["schemas"]["PhotoStopKindEnum"];
export type PhotoChoice = components["schemas"]["PhotoChoice"];
export type GalleryPhoto = components["schemas"]["GalleryPhoto"];
// Spec 075: the coverage on the front page, and choosing its photos
export type Coverage = components["schemas"]["Coverage"];
export type CoverageCard = components["schemas"]["CoverageCard"];
export type CoverageKind = components["schemas"]["CoverageKindEnum"];
export type CoveragePhoto = components["schemas"]["CoveragePhoto"];
export type CoverageResult = components["schemas"]["CoverageResult"];
export type CoverageWinners = components["schemas"]["CoverageWinners"];
export type CoverageLink = components["schemas"]["CoverageLink"];
export type FrontPhotos = components["schemas"]["FrontPhotos"];
export type FrontPhoto = components["schemas"]["FrontPhoto"];
export type FrontPhotoChange = components["schemas"]["FrontPhotoChange"];
export type PhotoFront = components["schemas"]["PhotoFrontEnum"];
// Spec 078: what the picture of a link says
export type LinkPhoto = components["schemas"]["LinkPhoto"];
export type PersonCard = components["schemas"]["PersonCard"];
export type ProgrammeCard = components["schemas"]["ProgrammeCard"];
