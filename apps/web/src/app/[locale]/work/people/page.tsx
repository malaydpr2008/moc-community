"use client";

import * as React from "react";
import { ArrowLeft, Check, Search, ShieldCheck, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { apiFetch, type AdminMemberProfile, type FestivalList } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Link } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { canBeLimitedToEvent } from "@/lib/roles";
import { cn } from "@/lib/utils";
import { plainError } from "@/lib/connection";

/** The roles in the order people think about them; each has one plain sentence. */
const ROLE_CARDS = ["MEMBER_MANAGER", "EDITOR", "ORGANIZER", "SCORER", "JUDGE", "ADMIN"] as const;

type Role = AdminMemberProfile["roles"][number];

/** Spec 010 US3: give and remove roles with cards in plain words (Admins); others only look. */
export default function PeopleAndRolesPage() {
  return (
    <React.Suspense fallback={null}>
      <People />
    </React.Suspense>
  );
}

function People() {
  const t = useTranslations("people");
  const locale = useLocale();
  const { session } = useAuth();
  const canChange = Boolean(session.is_global_admin);
  const params = useSearchParams();
  const [query, setQuery] = React.useState("");
  const [people, setPeople] = React.useState<AdminMemberProfile[]>([]);
  const [events, setEvents] = React.useState<FestivalList[]>([]);
  const [openId, setOpenId] = React.useState<string | null>(params?.get("member") ?? null);
  const [scope, setScope] = React.useState<Record<string, string>>({});
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const load = React.useCallback(async () => {
    const qs = new URLSearchParams({ kind: "member" });
    if (query.trim()) qs.set("q", query.trim());
    const res = await apiFetch<AdminMemberProfile[]>(`/api/v1/admin/members/?${qs.toString()}`);
    if (res.ok && res.data) setPeople(res.data);
  }, [query]);

  React.useEffect(() => {
    const timer = setTimeout(() => void load(), 250);
    return () => clearTimeout(timer);
  }, [load]);

  React.useEffect(() => {
    void fetchFestivals(true).then((res) => res.ok && res.data && setEvents(res.data));
  }, []);

  const eventName = (id: string | null | undefined) => {
    const event = events.find((e) => e.id === id);
    return event ? pickField(locale, event, "short_name") || pickField(locale, event, "title") : t("oneEvent");
  };

  const person = people.find((p) => p.id === openId) ?? null;

  async function give(role: string) {
    if (!person) return;
    setBusy(true);
    setError(null);
    const scoped = canBeLimitedToEvent(role) ? scope[role] || null : null;
    const res = await apiFetch("/api/v1/admin/roles/", {
      method: "POST",
      body: JSON.stringify({ member_id: person.id, role, scope_festival_id: scoped }),
    });
    setBusy(false);
    if (!res.ok) setError(plainError(res));
    await load();
  }

  async function remove(assignment: Role) {
    setBusy(true);
    setError(null);
    const res = await apiFetch(`/api/v1/admin/roles/${assignment.id}/`, { method: "DELETE" });
    setBusy(false);
    if (!res.ok) setError(res.status === 400 ? t("lastAdmin") : res.error);
    await load();
  }

  return (
    <MemberStaffGate next="/work/people">
      <div className="mx-auto max-w-3xl space-y-5">
        <div>
          <h1 className="flex items-center gap-2 font-heading text-2xl font-bold">
            <ShieldCheck className="h-6 w-6 text-primary" />
            {t("title")}
          </h1>
          <p className="text-base text-muted-foreground">{canChange ? t("intro") : t("introViewOnly")}</p>
        </div>

        {!person && (
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-4 h-4 w-4 text-muted-foreground" />
              <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("search")} className="min-h-12 pl-9 text-base" />
            </div>
            <p className="text-sm text-muted-foreground">{t("onlySignedIn")}</p>
            <ul className="space-y-2">
              {people.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => setOpenId(p.id)}
                    className="flex min-h-14 w-full items-center justify-between gap-3 rounded-xl border border-border bg-card p-3 text-left hover:border-primary"
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{p.full_name}</span>
                      <span className="block truncate text-sm text-muted-foreground">
                        {(p.roles ?? []).length
                          ? (p.roles ?? [])
                              .map((r) => `${t(`roles.${r.role}.name`)}${r.scope_festival_id ? ` (${eventName(r.scope_festival_id)})` : ""}`)
                              .join(", ")
                          : t("noRoles")}
                      </span>
                    </span>
                    <span className="shrink-0 text-sm font-semibold text-primary">{canChange ? t("change") : t("view")}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}

        {person && (
          <div className="space-y-4">
            <button type="button" onClick={() => setOpenId(null)} className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground">
              <ArrowLeft className="h-4 w-4" />
              {t("allPeople")}
            </button>
            <div>
              <h2 className="text-xl font-bold">{person.full_name}</h2>
              <p className="text-sm text-muted-foreground">{person.email}</p>
            </div>
            {error && <p role="alert" className="text-base font-semibold text-destructive">{error}</p>}
            <div className="grid gap-3 sm:grid-cols-2">
              {ROLE_CARDS.map((role) => {
                const held = (person.roles ?? []).filter((r) => r.role === role);
                const site = held.some((r) => !r.scope_festival_id);
                return (
                  <section key={role} className={cn("rounded-xl border bg-card p-4", held.length ? "border-primary" : "border-border")}>
                    <h3 className="flex items-center gap-2 text-lg font-bold">
                      {held.length > 0 && <Check className="h-5 w-5 text-primary" />}
                      {t(`roles.${role}.name`)}
                    </h3>
                    <p className="mt-1 text-sm text-muted-foreground">{t(`roles.${role}.what`)}</p>
                    {held.length > 0 && (
                      <ul className="mt-3 space-y-2">
                        {held.map((r) => (
                          <li key={r.id} className="flex items-center justify-between gap-2 rounded-lg bg-secondary px-3 py-2 text-sm">
                            <span className="font-semibold">{r.scope_festival_id ? eventName(r.scope_festival_id) : canBeLimitedToEvent(role) ? t("everywhere") : t("wholeSite")}</span>
                            {canChange && (
                              <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void remove(r)} aria-label={t("removeLabel", { role: t(`roles.${role}.name`) })}>
                                <X className="h-4 w-4" />
                                {t("remove")}
                              </Button>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                    {canChange && !site && (
                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        {canBeLimitedToEvent(role) && (
                          <select
                            aria-label={t("whichEvents")}
                            value={scope[role] ?? ""}
                            onChange={(e) => setScope((s) => ({ ...s, [role]: e.target.value }))}
                            className="min-h-12 max-w-full flex-1 rounded-lg border border-input bg-background px-2 text-sm"
                          >
                            <option value="">{t("allEvents")}</option>
                            {events.map((ev) => (
                              <option key={ev.id} value={ev.id}>
                                {t("onlyEvent", { name: eventName(ev.id) })}
                              </option>
                            ))}
                          </select>
                        )}
                        <Button type="button" size="sm" disabled={busy} onClick={() => void give(role)}>
                          {t("give")}
                        </Button>
                      </div>
                    )}
                  </section>
                );
              })}
            </div>
            <Link href={`/work/members/${person.id}`} className="inline-flex min-h-12 items-center text-sm font-semibold text-primary">
              {t("editDetails")}
            </Link>
          </div>
        )}
      </div>
    </MemberStaffGate>
  );
}
