import {
  apiFetch,
  type EventRegistrationPublic,
  type FestivalRequestsResponse,
  type IntakeOptions,
  type IntakePerson,
  type IntakeReceipt,
  type RegistrationRequestStaff,
  type VerificationSummary,
} from "@moc-community/api-client";

export type {
  FestivalRequestsResponse,
  IntakeOptions,
  IntakePerson,
  IntakeReceipt,
  RegistrationRequestStaff as IntakeStaffRequest,
  VerificationSummary,
};

export type IntakeFestivalOption = IntakeOptions["festival"];
export type IntakeCategoryOption = IntakeOptions["modules"][number]["categories"][number];
export type IntakeModuleOption = IntakeOptions["modules"][number];
export type IntakeCandidateMatch = RegistrationRequestStaff["candidate_matches"][number];
export type IntakeRequestItem = {
  category_id?: string;
  module_label?: string;
  category_label?: string;
  partner_mode?: "NONE" | "NAMED" | "LOOKING";
  partner_name?: string;
  partner_phone?: string;
  partner_phone_raw?: string;
  module_label_hi?: string;
  category_label_hi?: string;
  team_mode?: string;
  team_name?: string;
  team_players?: string[];
  performance_title?: string;
  warnings?: string[];
};
/** Which saved person each named player of a team is: group, then place in the list. */
export type PlayerLinks = Record<string, Record<string, string>>;

export function fetchIntakeOptions(slug: string) {
  return apiFetch<IntakeOptions>(`/api/v1/festivals/${encodeURIComponent(slug)}/intake/options/`);
}

/** Signed-in people only: me and my linked children, with what their cards lack (spec 038). */
export function fetchIntakePeople(slug: string) {
  return apiFetch<IntakePerson[]>(`/api/v1/festivals/${encodeURIComponent(slug)}/intake/people/`);
}

export function submitIntake(
  slug: string,
  body: {
    idempotency_key: string;
    website?: string;
    request_type: "NEW" | "ADD_EVENTS" | "CORRECTION";
    full_name: string;
    father_or_spouse_name?: string;
    gender?: string;
    date_of_birth?: string | null;
    approx_age?: number | null;
    village_unit?: string;
    district?: string;
    phone?: string;
    /** With the phone number, it lets the person link this sign-up to their profile later. */
    email?: string;
    is_on_behalf?: boolean;
    /** Signed-in people only: enter my own profile (FR-023). */
    for_self?: boolean;
    /** Signed-in people only: enter a child linked to my account (spec 038). */
    for_member_id?: string | null;
    submitted_by_name?: string;
    submitted_by_phone?: string;
    correction_note?: string;
    items?: Array<{
      category_id: string;
      partner_mode?: "NONE" | "NAMED" | "LOOKING";
      partner_name?: string;
      partner_phone?: string;
      performance_title?: string;
      team_mode?: "NONE" | "HAVE_TEAM" | "FIND_TEAM";
      team_name?: string;
      team_players?: string[];
      custom_responses?: Record<string, string>;
      rules_declaration_accepted?: boolean;
    }>;
  },
) {
  return apiFetch<IntakeReceipt>(`/api/v1/festivals/${encodeURIComponent(slug)}/intake/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function fetchIntakeStatus(slug: string, referenceCode: string) {
  return apiFetch<IntakeReceipt>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/intake/status/${encodeURIComponent(referenceCode.trim().toUpperCase())}/`,
  );
}

export function fetchFestivalRequests(
  slug: string,
  params?: { status?: string; type?: string; q?: string },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.type) qs.set("type", params.type);
  if (params?.q) qs.set("q", params.q);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<FestivalRequestsResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/requests/${query}`,
  );
}

export function approveRequest(
  requestId: string,
  body: {
    base_version?: number;
    review_note?: string;
    category_ids?: string[];
    partner_links?: Record<string, string>;
    player_links?: PlayerLinks;
    confirm_draw_made?: boolean;
    allow_non_new?: boolean;
    override_cap?: boolean;
  },
) {
  return apiFetch<RegistrationRequestStaff>(
    `/api/v1/requests/${encodeURIComponent(requestId)}/approve/`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function mergeRequest(
  requestId: string,
  body: {
    base_version?: number;
    target_member_id: string;
    field_choices?: Record<string, "existing" | "incoming">;
    add_items?: boolean;
    confirm_draw_made?: boolean;
    review_note?: string;
    override_cap?: boolean;
  },
) {
  return apiFetch<RegistrationRequestStaff>(
    `/api/v1/requests/${encodeURIComponent(requestId)}/merge/`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function applyCorrectionRequest(
  requestId: string,
  body: {
    base_version?: number;
    target_member_id: string;
    field_choices?: Record<string, "existing" | "incoming">;
    add_category_ids?: string[];
    remove_registration_ids?: string[];
    confirm_draw_made?: boolean;
    review_note?: string;
    override_cap?: boolean;
  },
) {
  return apiFetch<RegistrationRequestStaff>(
    `/api/v1/requests/${encodeURIComponent(requestId)}/apply-correction/`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function rejectRequest(
  requestId: string,
  body: { base_version?: number; review_note?: string },
) {
  return apiFetch<RegistrationRequestStaff>(
    `/api/v1/requests/${encodeURIComponent(requestId)}/reject/`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function undoAutoAddedRequest(
  requestId: string,
  body: { base_version?: number; review_note?: string },
) {
  return apiFetch<RegistrationRequestStaff>(
    `/api/v1/requests/${encodeURIComponent(requestId)}/undo/`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

/** One of three: another entry that looks for a partner, a person of the site, or a new name. */
export type PartnerChoice = { registration_b_id: string } | { member_b_id: string } | { guest_b_name: string };

export function combineCategoryPair(
  categoryId: string,
  body: { registration_a_id: string; pair_name?: string; override_cap?: boolean; suggestion_id?: string } & PartnerChoice,
) {
  return apiFetch<EventRegistrationPublic>(
    `/api/v1/categories/${encodeURIComponent(categoryId)}/pairs/combine/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function fetchVerificationSummary(slug: string) {
  return apiFetch<VerificationSummary>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/verification-summary/`,
  );
}
