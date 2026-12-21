import {
  apiFetch,
  type EditSuggestionApprove,
  type EditSuggestionListResponse,
  type EditSuggestionReject,
  type EditSuggestionStatusEnum,
  type EventFeedbackCreate,
  type EventFeedbackListResponse,
  type EventFeedbackModerate,
  type EventFeedbackNote,
  type EventFeedbackReply,
  type FeedbackStatusEnum,
  type FeedbackTopicEnum,
  type ParticipantSheetCounts,
  type ParticipantSheetFilters,
  type ParticipantSheetMemberPublic,
  type ParticipantSheetResponse,
  type ParticipantSheetRow,
  type ParticipantSheetStaffFields,
  type ParticipantSheetStaffMember,
  type ParticipantSheetVillageOption,
  type PartnerTargetSummary,
  type PatchedEventFeedbackUpdate,
  type RegistrationEditSuggestionCreate,
  type RegistrationEditSuggestionReceipt,
  type RegistrationEditSuggestionStaff,
} from "@moc-community/api-client";

export type {
  ParticipantSheetCounts,
  ParticipantSheetFilters,
  ParticipantSheetResponse,
  ParticipantSheetRow,
  ParticipantSheetStaffFields,
  ParticipantSheetStaffMember,
  ParticipantSheetVillageOption,
  PartnerTargetSummary,
};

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
  params?: { module?: string; category?: string; village?: string; q?: string },
) {
  const qs = new URLSearchParams();
  if (params?.module) qs.set("module", params.module);
  if (params?.category) qs.set("category", params.category);
  if (params?.village) qs.set("village", params.village);
  if (params?.q) qs.set("q", params.q);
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
