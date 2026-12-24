"use client";

import * as React from "react";
import { ArrowLeft, Check, Search, ShieldCheck, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { apiFetch, type AdminMemberProfile, type FestivalList } from "@moc-community/api-client";

import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Link } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { plainError } from "@/lib/connection";

type Role = AdminMemberProfile["roles"][number];

/** Who is a site admin (spec 061). Roles of an event are given on the page of the event, and only shown here. */
export default function PeopleAndRolesPage() {
  return (
    <React.Suspense fallback={null}>
      <People />
    </React.Suspense>
  );
}

function People() {
  const t = useTranslations("people");
  const tSure = useTranslations("alerts.access");
  const locale = useLocale();
  const params = useSearchParams();
  const [query, setQuery] = React.useState("");
  const [people, setPeople] = React.useState<AdminMemberProfile[]>([]);
  const [events, setEvents] = React.useState<FestivalList[]>([]);
  const [openId, setOpenId] = React.useState<string | null>(params?.get("member") ?? null);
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

  const roleName = (r: Role) =>
    `${t(`roles.${r.role}.name`)}${r.scope_festival_id ? ` (${eventName(r.scope_festival_id)})` : ""}`;

  const person = people.find((p) => p.id === openId) ?? null;

  // As on the server: a site role is one without an event.
  const siteRole = person?.roles?.find((r) => r.role === "ADMIN" && !r.scope_festival_id);
  const others = (person?.roles ?? []).filter((r) => r !== siteRole && r.role !== "MEMBER");

  async function give() {
    if (!person || !window.confirm(tSure("sure.ADMIN", { name: person.full_name }))) return;
    setBusy(true);
    setError(null);
    const res = await apiFetch("/api/v1/admin/roles/", {
      method: "POST",
      body: JSON.stringify({ member_id: person.id, role: "ADMIN", scope_festival_id: null }),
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
          <p className="text-base text-muted-foreground">{t("intro")}</p>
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
                              .map(roleName)
                              .join(", ")
                          : t("noRoles")}
                      </span>
                    </span>
                    <span className="shrink-0 text-sm font-semibold text-primary">{t("change")}</span>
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
            <section className={cn("rounded-xl border bg-card p-4", siteRole ? "border-primary" : "border-border")}>
              <h3 className="flex items-center gap-2 text-lg font-bold">
                {siteRole && <Check className="h-5 w-5 text-primary" />}
                {t("roles.ADMIN.name")}
              </h3>
              <p className="mt-1 text-base text-muted-foreground">{t("roles.ADMIN.what")}</p>
              {siteRole ? (
                <Button type="button" variant="outline" disabled={busy} onClick={() => void remove(siteRole)} aria-label={t("removeLabel", { role: t("roles.ADMIN.name") })} className="mt-3 min-h-12">
                  <X className="h-4 w-4" />
                  {t("remove")}
                </Button>
              ) : (
                <Button type="button" disabled={busy} onClick={() => void give()} className="mt-3 min-h-12">
                  {t("give")}
                </Button>
              )}
            </section>
            {others.length > 0 && (
              <section>
                <h3 className="text-lg font-bold">{t("otherRoles")}</h3>
                <ul className="mt-2 space-y-2">
                  {others.map((r) => (
                    <li key={r.id} className="rounded-xl bg-secondary px-3.5 py-3">
                      <strong className="block break-words">{roleName(r)}</strong>
                      <span className="block break-words text-muted-foreground">{t(`roles.${r.role}.what`)}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <p className="text-base text-muted-foreground">{t("eventRolesHint")}</p>
            <Link href={`/work/members/${person.id}`} className="inline-flex min-h-12 items-center text-sm font-semibold text-primary">
              {t("editDetails")}
            </Link>
          </div>
        )}
      </div>
    </MemberStaffGate>
  );
}
