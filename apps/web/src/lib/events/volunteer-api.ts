import {
  apiFetch,
  type GiveTask,
  type MyVolunteering,
  type OfferHelp,
  type SwitchControls,
  type VolunteerDecision,
  type VolunteerList,
  type VolunteerTask,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

export function fetchMyVolunteering(slug: string) {
  return apiFetch<MyVolunteering>(`${event(slug)}/volunteer/`, { cache: "no-store" });
}

/** No tasks takes the offer back. */
export function offerHelp(slug: string, body: OfferHelp) {
  return apiFetch<MyVolunteering>(`${event(slug)}/volunteer/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/** Organizers only: names of people, so it is never kept on the phone. */
export function fetchVolunteers(slug: string) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/`, { cache: "no-store" });
}

export function decideVolunteers(slug: string, ids: string[], decision: VolunteerDecision) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/decide/`, {
    method: "POST",
    body: JSON.stringify({ ids, decision }),
  });
}

/** Approve, if nobody did yet, and give a task with an end, in one step (ADR 0016). */
export function giveVolunteerTask(slug: string, body: GiveTask) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/give-task/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Permanent controls (spec 055). Whoever was not approved yet is approved with it. */
export function switchControls(slug: string, body: SwitchControls) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/controls/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** The task ends now; the person stays in the team. */
export function takeVolunteerTask(slug: string, taskId: string) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/given-tasks/${taskId}/`, { method: "DELETE" });
}

export function setVolunteerTasksOff(slug: string, tasksOff: VolunteerTask[]) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/tasks/`, {
    method: "PUT",
    body: JSON.stringify({ tasks_off: tasksOff }),
  });
}

/** Empty removes it. The link is private: never keep it on the phone. */
export function setVolunteerGroup(slug: string, link: string) {
  return apiFetch<VolunteerList>(`${event(slug)}/volunteers/group/`, {
    method: "PUT",
    body: JSON.stringify({ link }),
  });
}
