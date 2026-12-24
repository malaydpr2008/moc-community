import {
  apiFetch,
  type ControlBoard,
  type ControlLimits,
  type ControlMatches,
  type EventAdminArea,
  type EventAdminTeam,
  type FoundPerson,
  type GiveMatch,
  type LateGroup,
  type LatePlayer,
  type MatchByCode,
  type MatchPlayer,
  type MatchScorers,
  type MyScoring,
  type OpenScoring,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;
const fresh = { cache: "no-store" } as const;
const send = (method: string, body?: unknown) => ({
  method,
  ...(body === undefined ? {} : { body: JSON.stringify(body) }),
});

export const fetchControl = (slug: string) => apiFetch<ControlBoard>(`${event(slug)}/control/`, fresh);

/** Every match with its steps, for the event admins and the owner (spec 057). */
export const fetchControlMatches = (slug: string) => apiFetch<ControlMatches>(`${event(slug)}/control/matches/`, fresh);

export const fetchControlCount = (slug: string) => apiFetch<{ count: number }>(`${event(slug)}/control/count/`, fresh);

export const setControlLimits = (slug: string, limits: ControlLimits) =>
  apiFetch<ControlLimits>(`${event(slug)}/control/limits/`, send("PUT", limits));

// The help desk of a match day needs the server: names of people are never kept on the phone.
export const fetchMatchPlayers = (slug: string, matchId: string) =>
  apiFetch<MatchPlayer[]>(`${event(slug)}/control/matches/${matchId}/players/`, fresh);

/** The number of one player, for this call only. The server notes who called whom. */
export const callPlayer = (slug: string, matchId: string, memberId: string) =>
  apiFetch<{ phone: string }>(`${event(slug)}/control/call/`, send("POST", { match_id: matchId, member_id: memberId }));

export const fetchLateGroups = (slug: string) => apiFetch<LateGroup[]>(`${event(slug)}/control/late/`, fresh);

export const addLatePlayer = (slug: string, body: LatePlayer) =>
  apiFetch<{ registration_id: string; name: string }>(`${event(slug)}/control/late/`, send("POST", body));

export const findPeopleFor = (slug: string, page: "control" | "event-admins", text: string) =>
  apiFetch<FoundPerson[]>(`${event(slug)}/${page}/people/?q=${encodeURIComponent(text)}`, fresh);

// Only for the owner of the site (ADR 0016).
export const fetchEventAdmins = (slug: string) => apiFetch<EventAdminTeam>(`${event(slug)}/event-admins/`, fresh);

export const chooseEventAdmin = (slug: string, memberId: string, area: EventAdminArea) =>
  apiFetch<EventAdminTeam>(`${event(slug)}/event-admins/`, send("POST", { member_id: memberId, area }));

export const stopEventAdmins = (slug: string, stopped: boolean) =>
  apiFetch<EventAdminTeam>(`${event(slug)}/event-admins/`, send("PUT", { stopped }));

/** The number of an event admin who does not answer, for this call only. */
export const callEventAdmin = (slug: string, id: string) =>
  apiFetch<{ phone: string }>(`${event(slug)}/event-admins/${id}/call/`, send("POST"));

export const removeEventAdmin = (slug: string, id: string) =>
  apiFetch<EventAdminTeam>(`${event(slug)}/event-admins/${id}/`, send("DELETE"));

// Spec 055: one match has one scorer. Names of people are never kept on the phone.
export const fetchMatchScorers = (slug: string, itemId: string) =>
  apiFetch<MatchScorers>(`${event(slug)}/scoring/${itemId}/`, fresh);

/** Without `member_id` it is for the admin who taps. */
export const giveMatch = (slug: string, itemId: string, body: GiveMatch) =>
  apiFetch<{ item_ids: string[] }>(`${event(slug)}/scoring/${itemId}/`, send("POST", body));

export const takeMatchBack = (slug: string, itemId: string, memberId: string) =>
  apiFetch<null>(`${event(slug)}/scoring/${itemId}/take-back/`, send("POST", { member_id: memberId }));

/** For the admins, beside the schedule: who scores each open match, and how many want to. */
export const fetchOpenScoring = (slug: string) => apiFetch<OpenScoring>(`${event(slug)}/scoring/open/`, fresh);

/** For a volunteer: my matches, and those without a scorer. */
export const fetchMyScoring = (slug: string) => apiFetch<MyScoring>(`${event(slug)}/scoring/`, fresh);

export const askForMatch = (slug: string, itemId: string, wants: boolean) =>
  apiFetch<MyScoring>(`${event(slug)}/scoring/${itemId}/ask/`, send("POST", { wants }));

export const giveUpMatch = (slug: string, itemId: string) =>
  apiFetch<MyScoring>(`${event(slug)}/scoring/${itemId}/give-up/`, send("POST"));

/** The match behind a scanned code. Visitors may read it, members may ask for it. */
export const fetchByCode = (itemId: string) => apiFetch<MatchByCode>(`/api/v1/scoring/${itemId}/`, fresh);

/** `instead`: this match, and not the one I asked for before. */
export const askByCode = (itemId: string, instead = false) =>
  apiFetch<MatchByCode>(`/api/v1/scoring/${itemId}/`, send("POST", { instead }));
