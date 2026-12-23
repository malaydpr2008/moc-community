import {
  apiFetch,
  type ControlBoard,
  type ControlLimits,
  type EventAdminArea,
  type EventAdminTeam,
  type FoundPerson,
  type LateGroup,
  type LatePlayer,
  type MatchPlayer,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;
const fresh = { cache: "no-store" } as const;
const send = (method: string, body?: unknown) => ({
  method,
  ...(body === undefined ? {} : { body: JSON.stringify(body) }),
});

export const fetchControl = (slug: string) => apiFetch<ControlBoard>(`${event(slug)}/control/`, fresh);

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
