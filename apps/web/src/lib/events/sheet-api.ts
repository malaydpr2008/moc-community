import {
  apiFetch,
  type AdminDirectEditResponse,
  type ClaimActivity,
  type EditSuggestionApprove,
  type EditSuggestionListResponse,
  type EditSuggestionReject,
  type EditSuggestionStatusEnum,
  type EntryPaymentDisplayStatusEnum,
  type EventFeedbackCreate,
  type EventFeedbackListResponse,
  type EventFeedbackModerate,
  type EventFeedbackNote,
  type EventFeedbackReply,
  type FeeBillingBasisEnum,
  type FeeRegisterGame,
  type FeeRegisterRow,
  type FeeRegisterSummary,
  type FeeVerificationRegisterResponse,
  type FeedbackStatusEnum,
  type FeedbackTopicEnum,
  type IdentityClaimCounts,
  type IdentityClaimCreate,
  type IdentityClaimDecision,
  type IdentityClaimListResponse,
  type IdentityClaimProfileSnapshot,
  type IdentityClaimReceipt,
  type IdentityClaimStaff,
  type MemberFeeSummary,
  type MySheetClaim,
  type MySheetEditSuggestion,
  type MySheetEntry,
  type MySheetPaymentReceipt,
  type MySheetStatusResponse,
  type NominationCategoryOption,
  type OfficialPaymentReceipt,
  type OfficialPaymentReceiptFestival,
  type OfficialPaymentReceiptItem,
  type ParticipantPaymentStatusEnum,
  type ParticipantSheetCounts,
  type ParticipantSheetFestival,
  type ParticipantSheetFilters,
  type ParticipantSheetMemberPublic,
  type ParticipantSheetResponse,
  type ParticipantSheetRow,
  type ParticipantSheetStaffFields,
  type ParticipantSheetStaffMember,
  type ParticipantSheetVillageOption,
  type PartnerTargetSummary,
  type PatchedAdminDirectEdit,
  type PatchedEventFeedbackUpdate,
  type PaymentReceiptApprove,
  type PaymentReceiptCounts,
  type PaymentReceiptDecision,
  type PaymentReceiptListResponse,
  type PaymentReceiptReceipt,
  type PaymentReceiptStaff,
  type PaymentReceiptStatusEnum,
  type PaymentReceiptTargetStaff,
  type PaymentReceiptVoid,
  type PaymentReconciliationActivity,
  type PaymentReconciliationResponse,
  type PaymentReconciliationSummary,
  type PaymentReconciliationVerifier,
  type PublicIntakeResponse,
  type RegistrationEditSuggestionCreate,
  type RegistrationEditSuggestionReceipt,
  type RegistrationEditSuggestionStaff,
  type StaffIntakeResponse,
  type TalentNominationCounts,
  type TalentNominationListResponse,
  type TalentNominationOptions,
  type TalentNominationPublishResponse,
  type TalentNominationReceipt,
  type TalentNominationReview,
  type TalentNominationReviewStatusEnum,
  type TalentNominationStaffItem,
  type TalentNominationStatusEnum,
} from "@moc-community/api-client";

export type {
  AdminDirectEditResponse,
  ClaimActivity,
  EntryPaymentDisplayStatusEnum,
  FeeBillingBasisEnum,
  FeeRegisterGame,
  FeeRegisterRow,
  FeeRegisterSummary,
  FeeVerificationRegisterResponse,
  IdentityClaimCounts,
  IdentityClaimCreate,
  IdentityClaimDecision,
  IdentityClaimListResponse,
  IdentityClaimProfileSnapshot,
  IdentityClaimReceipt,
  IdentityClaimStaff,
  MemberFeeSummary,
  MySheetClaim,
  MySheetEditSuggestion,
  MySheetEntry,
  MySheetPaymentReceipt,
  MySheetStatusResponse,
  NominationCategoryOption,
  OfficialPaymentReceipt,
  OfficialPaymentReceiptFestival,
  OfficialPaymentReceiptItem,
  ParticipantPaymentStatusEnum,
  ParticipantSheetCounts,
  ParticipantSheetFestival,
  ParticipantSheetFilters,
  ParticipantSheetResponse,
  ParticipantSheetRow,
  ParticipantSheetStaffFields,
  ParticipantSheetStaffMember,
  ParticipantSheetVillageOption,
  PartnerTargetSummary,
  PatchedAdminDirectEdit,
  PaymentReceiptApprove,
  PaymentReceiptCounts,
  PaymentReceiptDecision,
  PaymentReceiptListResponse,
  PaymentReceiptReceipt,
  PaymentReceiptStaff,
  PaymentReceiptStatusEnum,
  PaymentReceiptTargetStaff,
  PaymentReceiptVoid,
  PaymentReconciliationActivity,
  PaymentReconciliationResponse,
  PaymentReconciliationSummary,
  PaymentReconciliationVerifier,
  PublicIntakeResponse,
  StaffIntakeResponse,
  TalentNominationCounts,
  TalentNominationListResponse,
  TalentNominationOptions,
  TalentNominationPublishResponse,
  TalentNominationReceipt,
  TalentNominationReview,
  TalentNominationReviewStatusEnum,
  TalentNominationStaffItem,
  TalentNominationStatusEnum,
};

export type NominationOptionsResponse = TalentNominationOptions;

export type ParticipantSheetMember = ParticipantSheetMemberPublic;
export type EditSuggestionStatus = EditSuggestionStatusEnum;
export type EditSuggestionReceipt = RegistrationEditSuggestionReceipt;
export type EditSuggestionStaffItem = RegistrationEditSuggestionStaff;
export type EditSuggestionsListResponse = EditSuggestionListResponse;
export type FeedbackTopic = FeedbackTopicEnum;
export type FeedbackStatus = FeedbackStatusEnum;
export type FeedbackNote = EventFeedbackNote;
export type FeedbackListResponse = EventFeedbackListResponse;
export type FeedbackUpdatePayload = PatchedEventFeedbackUpdate;

export interface EditSuggestionProposedChanges {
  full_name?: string;
  full_name_hi?: string;
  village_unit?: string;
  village_unit_hi?: string;
  category_id?: string;
  partner_name?: string;
  partner_registration_id?: string | null;
  needs_partner?: boolean;
  withdraw?: boolean;
  phone?: string;
  date_of_birth?: string | null;
  approx_age?: number | null;
  gender?: string;
  father_or_spouse_name?: string;
  district?: string;
}

export type EditSuggestionCreatePayload = Omit<
  RegistrationEditSuggestionCreate,
  "proposed_changes" | "reason_note" | "submitter_name" | "submitter_phone"
> & {
  proposed_changes: EditSuggestionProposedChanges;
  reason_note?: string;
  submitter_name?: string;
  submitter_phone?: string;
};

export type FeedbackCreatePayload = EventFeedbackCreate;

export function fetchParticipantSheet(
  slug: string,
  params?: {
    module?: string;
    category?: string;
    village?: string;
    q?: string;
    include_withdrawn?: boolean;
  },
) {
  const qs = new URLSearchParams();
  if (params?.module) qs.set("module", params.module);
  if (params?.category) qs.set("category", params.category);
  if (params?.village) qs.set("village", params.village);
  if (params?.q) qs.set("q", params.q);
  if (params?.include_withdrawn) qs.set("include_withdrawn", "1");
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<ParticipantSheetResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/participant-sheet/${query}`,
  );
}

export function submitRegistrationEditSuggestion(
  slug: string,
  payload: EditSuggestionCreatePayload,
) {
  const body: RegistrationEditSuggestionCreate = {
    registration_id: payload.registration_id,
    target_member_id: payload.target_member_id ?? null,
    proposed_changes: payload.proposed_changes as Record<string, unknown>,
    reason_note: payload.reason_note ?? "",
    submitter_name: payload.submitter_name ?? "",
    submitter_phone: payload.submitter_phone ?? "",
  };
  return apiFetch<EditSuggestionReceipt>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/edit-suggestions/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchFestivalEditSuggestions(
  slug: string,
  params?: { status?: EditSuggestionStatus | "ALL" },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<EditSuggestionsListResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/edit-suggestions/${query}`,
  );
}

export function approveRegistrationEditSuggestion(
  suggestionId: string,
  payload?: Partial<EditSuggestionApprove>,
) {
  const body: EditSuggestionApprove = {
    review_note: payload?.review_note ?? "",
    override_cap: payload?.override_cap ?? false,
  };
  return apiFetch<EditSuggestionStaffItem>(
    `/api/v1/edit-suggestions/${encodeURIComponent(suggestionId)}/approve/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function rejectRegistrationEditSuggestion(
  suggestionId: string,
  payload?: Partial<EditSuggestionReject>,
) {
  const body: EditSuggestionReject = {
    review_note: payload?.review_note ?? "",
  };
  return apiFetch<EditSuggestionStaffItem>(
    `/api/v1/edit-suggestions/${encodeURIComponent(suggestionId)}/reject/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchMySheetStatus(slug: string) {
  return apiFetch<MySheetStatusResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/my-sheet-status/`,
  );
}

export function submitIdentityClaim(
  slug: string,
  payload: { target_member_id: string; verification_note?: string },
) {
  const body: IdentityClaimCreate = {
    target_member_id: payload.target_member_id,
    verification_note: payload.verification_note ?? "",
  };
  return apiFetch<IdentityClaimReceipt>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/identity-claims/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchFestivalIdentityClaims(
  slug: string,
  params?: { status?: EditSuggestionStatus | "ALL" },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<IdentityClaimListResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/identity-claims/${query}`,
  );
}

export function approveIdentityClaim(
  claimId: string,
  payload?: { review_note?: string },
) {
  const body: IdentityClaimDecision = {
    review_note: payload?.review_note ?? "",
  };
  return apiFetch<IdentityClaimStaff>(
    `/api/v1/identity-claims/${encodeURIComponent(claimId)}/approve/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function rejectIdentityClaim(
  claimId: string,
  payload?: { review_note?: string },
) {
  const body: IdentityClaimDecision = {
    review_note: payload?.review_note ?? "",
  };
  return apiFetch<IdentityClaimStaff>(
    `/api/v1/identity-claims/${encodeURIComponent(claimId)}/reject/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function submitPaymentReceipt(slug: string, formData: FormData) {
  return apiFetch<PaymentReceiptReceipt>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/payment-receipts/`,
    {
      method: "POST",
      body: formData,
    },
  );
}

export function fetchFestivalPaymentReceipts(
  slug: string,
  params?: { status?: PaymentReceiptStatusEnum | "ALL"; village?: string },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  const village = params?.village?.trim();
  if (village) qs.set("village", village);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaymentReceiptListResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/payment-receipts/${query}`,
  );
}

export function fetchOfficialPaymentReceipt(receiptId: string) {
  return apiFetch<OfficialPaymentReceipt>(
    `/api/v1/payment-receipts/${encodeURIComponent(receiptId)}/official/`,
  );
}

export function approvePaymentReceipt(
  receiptId: string,
  payload?: { review_note?: string; verified_amount?: number | null },
) {
  const body: PaymentReceiptApprove = {
    review_note: payload?.review_note ?? "",
  };
  if (payload?.verified_amount !== undefined) {
    body.verified_amount = payload.verified_amount;
  }
  return apiFetch<PaymentReceiptStaff>(
    `/api/v1/payment-receipts/${encodeURIComponent(receiptId)}/approve/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function rejectPaymentReceipt(
  receiptId: string,
  payload?: { review_note?: string },
) {
  const body: PaymentReceiptDecision = {
    review_note: payload?.review_note ?? "",
  };
  return apiFetch<PaymentReceiptStaff>(
    `/api/v1/payment-receipts/${encodeURIComponent(receiptId)}/reject/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function voidPaymentReceipt(
  receiptId: string,
  payload: PaymentReceiptVoid,
) {
  const body: PaymentReceiptVoid = {
    void_reason: payload.void_reason.trim(),
  };
  return apiFetch<PaymentReceiptStaff>(
    `/api/v1/payment-receipts/${encodeURIComponent(receiptId)}/void/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchPaymentReconciliation(
  slug: string,
  params?: {
    status?: PaymentReceiptStatusEnum | "ALL";
    module?: string;
    q?: string;
  },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.module) qs.set("module", params.module);
  const q = params?.q?.trim();
  if (q) qs.set("q", q);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaymentReconciliationResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/payment-reconciliation/${query}`,
  );
}

export function directEditParticipantRow(
  slug: string,
  registrationId: string,
  payload: PatchedAdminDirectEdit,
) {
  return apiFetch<AdminDirectEditResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/participant-sheet/${encodeURIComponent(registrationId)}/direct-edit/`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

export function fetchFestivalFeedback(
  slug: string,
  params?: { module?: string; topic?: FeedbackTopic; include_hidden?: boolean },
) {
  const qs = new URLSearchParams();
  if (params?.module) qs.set("module", params.module);
  if (params?.topic) qs.set("topic", params.topic);
  if (params?.include_hidden) qs.set("include_hidden", "1");
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<FeedbackListResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/feedback/${query}`,
  );
}

export function createFestivalFeedback(slug: string, payload: FeedbackCreatePayload) {
  return apiFetch<FeedbackNote>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/feedback/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function updateFestivalFeedback(noteId: string, payload: FeedbackUpdatePayload) {
  return apiFetch<FeedbackNote>(`/api/v1/feedback/${encodeURIComponent(noteId)}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteFestivalFeedback(noteId: string) {
  return apiFetch<null>(`/api/v1/feedback/${encodeURIComponent(noteId)}/`, {
    method: "DELETE",
  });
}

export function replyFestivalFeedback(noteId: string, organizer_reply: string) {
  const body: EventFeedbackReply = { organizer_reply };
  return apiFetch<FeedbackNote>(
    `/api/v1/feedback/${encodeURIComponent(noteId)}/reply/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function moderateFestivalFeedback(
  noteId: string,
  status: FeedbackStatus,
  reason?: string,
) {
  const body: EventFeedbackModerate = { status, reason: reason ?? "" };
  return apiFetch<FeedbackNote>(
    `/api/v1/feedback/${encodeURIComponent(noteId)}/moderate/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchNominationOptions(slug: string) {
  return apiFetch<TalentNominationOptions>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/talent-nominations/options/`,
  );
}

export function submitTalentNomination(slug: string, formData: FormData) {
  return apiFetch<TalentNominationReceipt>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/talent-nominations/`,
    {
      method: "POST",
      body: formData,
    },
  );
}

export function fetchFestivalNominations(
  slug: string,
  params?: { status?: TalentNominationStatusEnum | "ALL" },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<TalentNominationListResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/talent-nominations/${query}`,
  );
}

export function reviewTalentNomination(
  nominationId: string,
  payload: TalentNominationReview,
) {
  return apiFetch<TalentNominationStaffItem>(
    `/api/v1/talent-nominations/${encodeURIComponent(nominationId)}/review/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function publishTalentNomination(nominationId: string) {
  return apiFetch<TalentNominationPublishResponse>(
    `/api/v1/talent-nominations/${encodeURIComponent(nominationId)}/publish/`,
    { method: "POST" },
  );
}

export function unpublishTalentNomination(nominationId: string) {
  return apiFetch<TalentNominationPublishResponse>(
    `/api/v1/talent-nominations/${encodeURIComponent(nominationId)}/unpublish/`,
    { method: "POST" },
  );
}

export function fetchFeeVerificationRegister(
  slug: string,
  params?: { group_by?: "player" | "village" | "activity"; module?: string },
) {
  const qs = new URLSearchParams();
  if (params?.group_by) qs.set("group_by", params.group_by);
  if (params?.module) qs.set("module", params.module);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<FeeVerificationRegisterResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/fee-verification-register/${query}`,
  );
}
