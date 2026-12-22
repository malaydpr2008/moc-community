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
export type MyEntry = components["schemas"]["MyEntry"];
export type CategoryDivision = components["schemas"]["CategoryDivision"];
export type WinnersPage = components["schemas"]["WinnersPage"];
export type MemberMedals = components["schemas"]["MemberMedals"];
export type Medal = components["schemas"]["Medal"];
export type EventDashboard = components["schemas"]["EventDashboard"];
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
export type JudgeSheetResponse = components["schemas"]["JudgeSheetResponse"];
export type CategoryCulturalResults = components["schemas"]["CategoryCulturalResults"];
export type CulturalResultEntry = components["schemas"]["CulturalResultEntry"];
export type OrganizerJudgeScoreDetail = components["schemas"]["OrganizerJudgeScoreDetail"];
export type PopulateLineupResponse = components["schemas"]["PopulateLineupResponse"];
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
export type AssignedCulturalCategory = components["schemas"]["AssignedCulturalCategory"];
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
export type BracketTemplate = components["schemas"]["BracketTemplate"];
export type TeamGame = components["schemas"]["TeamGame"];
export type TeamRole = components["schemas"]["TeamRole"];
export type LastingTeam = components["schemas"]["LastingTeam"];
export type LastingTeamSummary = components["schemas"]["LastingTeamSummary"];
export type SquadPlayer = components["schemas"]["SquadPlayer"];
export type TeamList = components["schemas"]["TeamList"];
export type TeamPerson = components["schemas"]["TeamPerson"];
export type TeamEntryState = components["schemas"]["TeamEntryState"];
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
export type IntakeReceipt = components["schemas"]["IntakeReceipt"];
// Spec 032: invoices, the ready-to-open check and building teams
export type Invoice = components["schemas"]["Invoice"];
export type InvoiceEvent = components["schemas"]["InvoiceEvent"];
export type InvoiceLine = components["schemas"]["InvoiceLine"];
export type InvoicePlayer = components["schemas"]["InvoicePlayer"];
export type InvoiceTeam = components["schemas"]["InvoiceTeam"];
export type InvoiceLink = components["schemas"]["InvoiceLink"];
export type MarkedPaid = components["schemas"]["MarkedPaid"];
export type MarkInvoicesPaid = components["schemas"]["MarkInvoicesPaid"];
export type CashSheet = components["schemas"]["CashSheet"];
export type MoneyTotals = components["schemas"]["MoneyTotals"];
export type InvoiceStateEnum = components["schemas"]["InvoiceStateEnum"];
export type StaffInvoice = components["schemas"]["StaffInvoice"];
export type StaffInvoiceList = components["schemas"]["StaffInvoiceList"];
// Spec 033: one line per person, and people who may be on the list twice
export type EventPeople = components["schemas"]["EventPeople"];
export type ImportUndone = components["schemas"]["ImportUndone"];
export type PastImport = components["schemas"]["PastImport"];
export type EventPerson = components["schemas"]["EventPerson"];
export type MaybeSamePair = components["schemas"]["MaybeSamePair"];
export type PairDecision = components["schemas"]["PairDecision"];
export type CardsMade = components["schemas"]["CardsMade"];
export type InvoicePhotoSent = components["schemas"]["InvoicePhotoSent"];
export type Readiness = components["schemas"]["Readiness"];
export type ReadinessItem = components["schemas"]["ReadinessItem"];
export type HideEmptyGroups = components["schemas"]["HideEmptyGroups"];
export type BuildTeam = components["schemas"]["BuildTeam"];
export type TeamPlayerMatch = components["schemas"]["TeamPlayerMatch"];
export type PaymentModeEnum = components["schemas"]["PaymentModeEnum"];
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
export type ParticipantPaymentStatusEnum = components["schemas"]["ParticipantPaymentStatusEnum"];
export type PaymentReceiptStatusEnum = components["schemas"]["PaymentReceiptStatusEnum"];
export type ClaimActivity = components["schemas"]["ClaimActivity"];
export type MySheetEntry = components["schemas"]["MySheetEntry"];
export type MySheetClaim = components["schemas"]["MySheetClaim"];
export type MySheetEditSuggestion = components["schemas"]["MySheetEditSuggestion"];
export type MySheetPaymentReceipt = components["schemas"]["MySheetPaymentReceipt"];
export type MySheetStatusResponse = components["schemas"]["MySheetStatusResponse"];
export type IdentityClaimCreate = components["schemas"]["IdentityClaimCreate"];
export type IdentityClaimReceipt = components["schemas"]["IdentityClaimReceipt"];
export type IdentityClaimProfileSnapshot = components["schemas"]["IdentityClaimProfileSnapshot"];
export type IdentityClaimStaff = components["schemas"]["IdentityClaimStaff"];
export type IdentityClaimCounts = components["schemas"]["IdentityClaimCounts"];
export type IdentityClaimListResponse = components["schemas"]["IdentityClaimListResponse"];
export type IdentityClaimDecision = components["schemas"]["IdentityClaimDecision"];
export type PaymentReceiptReceipt = components["schemas"]["PaymentReceiptReceipt"];
export type PaymentReceiptTargetStaff = components["schemas"]["PaymentReceiptTargetStaff"];
export type PaymentReceiptStaff = components["schemas"]["PaymentReceiptStaff"];
export type PaymentReceiptCounts = components["schemas"]["PaymentReceiptCounts"];
export type PaymentReceiptListResponse = components["schemas"]["PaymentReceiptListResponse"];
export type PaymentReceiptDecision = components["schemas"]["PaymentReceiptDecision"];
// Spec 029 (US1 MVP): verified payment amount & Official Payment Receipt
export type PaymentReceiptApprove = components["schemas"]["PaymentReceiptApprove"];
export type OfficialPaymentReceiptFestival =
  components["schemas"]["OfficialPaymentReceiptFestival"];
export type OfficialPaymentReceiptItem = components["schemas"]["OfficialPaymentReceiptItem"];
export type OfficialPaymentReceipt = components["schemas"]["OfficialPaymentReceipt"];
// Spec 029 (US2): payment revocation & reconciliation dashboard
export type PaymentReceiptVoid = components["schemas"]["PaymentReceiptVoid"];
export type PaymentReconciliationSummary = components["schemas"]["PaymentReconciliationSummary"];
export type PaymentReconciliationActivity = components["schemas"]["PaymentReconciliationActivity"];
export type PaymentReconciliationVerifier = components["schemas"]["PaymentReconciliationVerifier"];
export type PaymentReconciliationResponse = components["schemas"]["PaymentReconciliationResponse"];
// Spec 029 (US3): offline printable entry-desk fee verification register
export type FeeRegisterSummary = components["schemas"]["FeeRegisterSummary"];
export type FeeRegisterGame = components["schemas"]["FeeRegisterGame"];
export type FeeRegisterRow = components["schemas"]["FeeRegisterRow"];
export type FeeVerificationRegisterResponse =
  components["schemas"]["FeeVerificationRegisterResponse"];
export type PatchedAdminDirectEdit = components["schemas"]["PatchedAdminDirectEdit"];
export type AdminDirectEditResponse = components["schemas"]["AdminDirectEditResponse"];
// Spec 028 (US1 MVP): per-game / per-entry fees & private fee summary
export type FeeBillingBasisEnum = components["schemas"]["FeeBillingBasisEnum"];
export type EntryPaymentDisplayStatusEnum =
  components["schemas"]["EntryPaymentDisplayStatusEnum"];
export type MemberFeeSummary = components["schemas"]["MemberFeeSummary"];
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
export type PaperworkScopeEnum = components["schemas"]["PaperworkScopeEnum"];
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
export type CallingQueueConfig = components["schemas"]["CallingQueueConfig"];
export type CallingQueueResponse = components["schemas"]["CallingQueueResponse"];
export type PerformanceStageStatus = components["schemas"]["PerformanceStageStatus"];
export type PerformanceStageStatusResponse =
  components["schemas"]["PerformanceStageStatusResponse"];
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

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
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

  const res = await fetch(path, {
    ...options,
    credentials: "include",
    headers,
  });

  if (res.status === 204) {
    return { ok: true, status: 204, data: null, error: null, errorBody: null };
  }

  let body: unknown = null;
  try {
    body = await res.json();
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
