/** What an event's first page says, by the date and by what is filled in (spec 038, story 1). */
import { COMMUNITY_TIME_ZONE, eventState, todayIso } from "./dates.ts";

const tag = (locale: string) => (locale === "hi" ? "hi-IN" : "en-IN");

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1));
}

/** The date as the big number of the page: "2–3", "January 2027", "Saturday and Sunday". */
export function bigDate(
  locale: string,
  start: string | null | undefined,
  end: string | null | undefined,
): { days: string; month: string; weekdays: string } | null {
  if (!start) return null;
  const last = end && end > start ? end : start;
  const a = utc(start);
  const b = utc(last);
  const fmt = (d: Date, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(tag(locale), { ...options, timeZone: "UTC" }).format(d);
  const num = (d: Date) => new Intl.NumberFormat(tag(locale)).format(d.getUTCDate());
  const monthYear = (d: Date) => fmt(d, { month: "long", year: "numeric" });
  const sameMonth = start.slice(0, 7) === last.slice(0, 7);
  const sameYear = start.slice(0, 4) === last.slice(0, 4);
  const count = Math.round((b.getTime() - a.getTime()) / 86_400_000) + 1;
  const day = (d: Date) => fmt(d, { weekday: "long" });
  return {
    days: count === 1 ? num(a) : `${num(a)}–${num(b)}`,
    month: sameMonth
      ? monthYear(b)
      : `${sameYear ? fmt(a, { month: "long" }) : monthYear(a)} – ${monthYear(b)}`,
    weekdays:
      count === 1
        ? day(a)
        : count === 2
          ? new Intl.ListFormat(tag(locale), { type: "conjunction" }).format([day(a), day(b)])
          : `${day(a)} – ${day(b)}`,
  };
}

/** "11:59 pm", and in Hindi as people say it: "रात 11:59 बजे". */
export function timeInWords(locale: string, iso: string): string {
  const at = new Date(iso);
  const zone = { timeZone: COMMUNITY_TIME_ZONE };
  if (locale !== "hi") {
    return new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", ...zone }).format(at);
  }
  const [hour = 0, minute = 0] = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", ...zone })
    .format(at)
    .split(":")
    .map(Number);
  const part = hour < 4 || hour >= 20 ? "रात" : hour < 12 ? "सुबह" : hour < 16 ? "दोपहर" : "शाम";
  return `${part} ${hour % 12 || 12}:${String(minute).padStart(2, "0")} बजे`;
}

/** "23 December, 11:59 pm" in the community's time zone. */
export function dayAndTime(locale: string, iso: string): string {
  const day = new Intl.DateTimeFormat(tag(locale), {
    day: "numeric",
    month: "long",
    timeZone: COMMUNITY_TIME_ZONE,
  }).format(new Date(iso));
  return `${day}, ${timeInWords(locale, iso)}`;
}

export interface HomeEvent {
  start_date?: string | null;
  end_date?: string | null;
  status?: string;
  public_intake_open?: boolean;
  entries_open_at?: string | null;
  lists_locked?: boolean;
}

export interface HomeSections {
  schedule?: boolean;
  winners?: boolean;
}

/** The one big button of the page. */
export type MainAction = "register" | "now" | "results" | "participants";
export type RegisterState = "open" | "notYet" | "late" | "closed";

export interface HomePlan {
  phase: "before" | "during" | "after";
  /** Day N of M while the event runs. */
  day: number;
  of: number;
  action: MainAction;
  register: RegisterState;
}

const NIGHT_END_HOURS = 4;

/** The event day at a moment: until 4 in the morning it is still the evening before, as on the server. */
export function eventDay(now: Date = new Date()): string {
  return todayIso(new Date(now.getTime() - NIGHT_END_HOURS * 3_600_000));
}

/** Before: register. During: what is on now. After: the results (FR-002 and FR-003). */
export function homePlan(
  event: HomeEvent,
  sections: HomeSections | null,
  now: Date = new Date(),
): HomePlan {
  const state = eventState(event.start_date, event.end_date, eventDay(now));
  const phase = state.kind === "live" ? "during" : state.kind === "finished" ? "after" : "before";
  const opens = event.entries_open_at ? new Date(event.entries_open_at).getTime() : 0;
  // ADR 0017: with locked lists a person can still ask, as after closing.
  const locked = Boolean(event.lists_locked) && phase !== "after";
  const register: RegisterState = locked
    ? "late"
    : event.public_intake_open
      ? "open"
      : opens > now.getTime()
        ? "notYet"
        : event.status === "REGISTRATION_CLOSED" && phase !== "after"
          ? "late"
          : "closed";
  const action: MainAction =
    phase === "after"
      ? sections?.winners
        ? "results"
        : "participants"
      : phase === "during"
        ? sections?.schedule
          ? "now"
          : register === "open"
            ? "register"
            : "participants"
        : register === "open"
          ? "register"
          : "participants";
  return {
    phase,
    day: state.kind === "live" ? state.day : 0,
    of: state.kind === "live" ? state.of : 0,
    action,
    register,
  };
}

export interface GameLike {
  kind: string;
  template_type: string;
}

/** Sports, cultural programs and fun games; judged and taking-part programs count as cultural. */
export function gameKinds<T extends GameLike>(
  modules: readonly T[],
): { sports: T[]; cultural: T[]; fun: T[] } {
  const isCultural = (m: T) =>
    m.kind === "CULTURAL" ||
    m.kind === "OTHER" ||
    m.template_type === "JUDGE_RUBRIC" ||
    m.template_type === "PARTICIPATION";
  return {
    fun: modules.filter((m) => m.kind === "FUN"),
    cultural: modules.filter((m) => m.kind !== "FUN" && isCultural(m)),
    sports: modules.filter((m) => m.kind !== "FUN" && !isCultural(m)),
  };
}
