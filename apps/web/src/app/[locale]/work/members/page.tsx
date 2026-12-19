"use client";

import * as React from "react";
import { ShieldAlert, UserPlus, Search, GitMerge } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import {
  apiFetch,
  type AdminMemberProfile,
  type FestivalList,
  type ScorerGuest,
} from "@moc-community/api-client";

import { useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { generateLocalClaimCode } from "@/lib/offline/claim-code";
import { fetchFestivals } from "@/lib/events/api";
import { localDb } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { canBeLimitedToEvent } from "@/lib/roles";
import { enqueueMemberMutation, generateUuidV4 } from "@/lib/offline/sync-client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const ROLES = ["ADMIN", "ORGANIZER", "SCORER", "JUDGE", "EDITOR", "MEMBER"] as const;

export default function WorkMembersPage() {
  const t = useTranslations("work");
  const tProfile = useTranslations("profile");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [members, setMembers] = React.useState<AdminMemberProfile[]>([]);
  const [guestsOnly, setGuestsOnly] = React.useState<ScorerGuest[]>([]);
  const [isAdminOrOrg, setIsAdminOrOrg] = React.useState(false);

  const [query, setQuery] = React.useState("");
  const [kind, setKind] = React.useState<"all" | "member" | "guest">("all");

  // Guest creation form
  const [guestName, setGuestName] = React.useState("");
  const [guestPhone, setGuestPhone] = React.useState("");
  const [guestAgeGroup, setGuestAgeGroup] = React.useState("");
  const [guestGender, setGuestGender] = React.useState("");
  const [createdCode, setCreatedCode] = React.useState<string | null>(null);

  // Merge target per guest ID
  const [mergeTargets, setMergeTargets] = React.useState<Record<string, string>>({});
  const [selectedRole, setSelectedRole] = React.useState<Record<string, string>>({});
  // Spec 019 Part D: Organizer, Scorer and Judge can be limited to one event ("" = every event).
  const [selectedScope, setSelectedScope] = React.useState<Record<string, string>>({});
  const [events, setEvents] = React.useState<FestivalList[]>([]);
  const locale = useLocale();
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!session.is_global_admin) return;
    void fetchFestivals(true).then((res) => res.ok && res.data && setEvents(res.data));
  }, [session.is_global_admin]);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/work/members");
    }
  }, [isLoading, session.authenticated, router]);

  const loadData = React.useCallback(async () => {
    if (!session.authenticated || !session.has_workspace_access) return;
    setError(null);
    if (!isOnline) {
      const localGuests = await localDb.members.where("scope").equals("guest").toArray();
      setIsAdminOrOrg(false);
      setGuestsOnly(localGuests as unknown as ScorerGuest[]);
      return;
    }
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (kind !== "all") params.set("kind", kind);
    const adminRes = await apiFetch<AdminMemberProfile[]>(
      `/api/v1/admin/members/?${params.toString()}`,
    );
    if (adminRes.ok && adminRes.data) {
      setIsAdminOrOrg(true);
      setMembers(adminRes.data);
      return;
    }
    setIsAdminOrOrg(false);
    const guestRes = await apiFetch<ScorerGuest[]>("/api/v1/guests/");
    if (guestRes.ok && guestRes.data) {
      setGuestsOnly(guestRes.data);
    }
  }, [session.authenticated, session.has_workspace_access, isOnline, query, kind]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  if (isLoading || !session.authenticated) return null;

  if (!session.has_workspace_access) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <CardHeader className="items-center">
          <ShieldAlert className="h-10 w-10 text-destructive" />
          <CardTitle className="pt-2">{t("accessDeniedTitle")}</CardTitle>
          <CardDescription>{t("accessDeniedBody")}</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const handleCreateGuest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCreatedCode(null);

    const guestId = generateUuidV4();
    const localCode = generateLocalClaimCode();
    const payload = {
      full_name: guestName.trim(),
      phone: guestPhone.trim(),
      age_group: guestAgeGroup,
      gender: guestGender,
      is_guest_profile: true,
      claim_code: localCode,
    };

    await enqueueMemberMutation({
      entityId: guestId,
      baseVersion: 0,
      payload,
      localRecord: {
        id: guestId,
        ...payload,
        directory_opt_in: false,
        version: 1,
        scope: "guest",
      },
      summary: `${payload.full_name} (Guest ${localCode})`,
    });

    await refreshLocalState();
    setCreatedCode(localCode);
    setGuestName("");
    setGuestPhone("");
    setGuestAgeGroup("");
    setGuestGender("");

    if (isOnline) {
      await syncNow();
    }
    await loadData();
  };

  const eventName = (id: string | null | undefined) => {
    const event = events.find((e) => e.id === id);
    if (!event) return "";
    return pickField(locale, event, "short_name") || pickField(locale, event, "title");
  };

  const handleAssignRole = async (memberId: string) => {
    const role = selectedRole[memberId] || "SCORER";
    const scope = canBeLimitedToEvent(role) ? selectedScope[memberId] || null : null;
    setError(null);
    const res = await apiFetch("/api/v1/admin/roles/", {
      method: "POST",
      body: JSON.stringify({ member_id: memberId, role, scope_festival_id: scope }),
    });
    if (!res.ok) {
      setError(res.error);
      return;
    }
    await loadData();
  };

  const handleRevokeRole = async (roleId: string) => {
    setError(null);
    const res = await apiFetch(`/api/v1/admin/roles/${roleId}/`, { method: "DELETE" });
    if (!res.ok) {
      setError(res.error);
      return;
    }
    await loadData();
  };

  const handleMergeGuest = async (guestId: string) => {
    const targetMemberId = mergeTargets[guestId];
    if (!targetMemberId) return;
    setError(null);
    const res = await apiFetch(`/api/v1/admin/guests/${guestId}/merge/`, {
      method: "POST",
      body: JSON.stringify({ target_member_id: targetMemberId }),
    });
    if (!res.ok) {
      setError(res.error);
      return;
    }
    await loadData();
  };

  const nonGuestMembers = members.filter((m) => !m.is_guest_profile);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("membersCardTitle")}</h1>
        <p className="text-sm text-muted-foreground">{t("membersCardDesc")}</p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
        >
          {error}
        </div>
      )}

      {/* Create Walk-In Guest Card (Admin, Organizer, or Scorer) */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserPlus className="h-5 w-5 text-primary" />
            {t("createGuestTitle")}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {createdCode && (
            <div
              role="status"
              className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-100"
            >
              {t("guestCreated")}{" "}
              <span className="font-mono text-base font-extrabold">{createdCode}</span>
            </div>
          )}
          <form onSubmit={handleCreateGuest} className="grid grid-cols-1 gap-3 sm:grid-cols-5">
            <div className="space-y-1">
              <Label htmlFor="guest-name">{tProfile("fullName")}</Label>
              <Input
                id="guest-name"
                required
                value={guestName}
                onChange={(e) => setGuestName(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="guest-phone">{tProfile("phone")}</Label>
              <Input
                id="guest-phone"
                value={guestPhone}
                onChange={(e) => setGuestPhone(e.target.value)}
                placeholder="+919876543210"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="guest-age">{tProfile("ageGroup")}</Label>
              <select
                id="guest-age"
                value={guestAgeGroup}
                onChange={(e) => setGuestAgeGroup(e.target.value)}
                className="flex h-11 w-full rounded-lg border border-input bg-background px-3 text-sm"
              >
                <option value="">{tProfile("ageGroups.empty")}</option>
                <option value="UNDER_12">{tProfile("ageGroups.UNDER_12")}</option>
                <option value="UNDER_16">{tProfile("ageGroups.UNDER_16")}</option>
                <option value="UNDER_19">{tProfile("ageGroups.UNDER_19")}</option>
                <option value="OPEN">{tProfile("ageGroups.OPEN")}</option>
                <option value="SENIOR_45_PLUS">{tProfile("ageGroups.SENIOR_45_PLUS")}</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="guest-gender">{tProfile("gender")}</Label>
              <select
                id="guest-gender"
                value={guestGender}
                onChange={(e) => setGuestGender(e.target.value)}
                className="flex h-11 w-full rounded-lg border border-input bg-background px-3 text-sm"
              >
                <option value="">{tProfile("genders.empty")}</option>
                <option value="MALE">{tProfile("genders.MALE")}</option>
                <option value="FEMALE">{tProfile("genders.FEMALE")}</option>
                <option value="OTHER">{tProfile("genders.OTHER")}</option>
                <option value="PREFER_NOT_TO_SAY">{tProfile("genders.PREFER_NOT_TO_SAY")}</option>
              </select>
            </div>
            <div className="flex items-end">
              <Button type="submit" className="w-full">
                {t("createGuestButton")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Admin / Organizer Full Member & Role Manager */}
      {isAdminOrOrg ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-60">
              <Search className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("searchMembers")}
                className="pl-9"
              />
            </div>
            <div className="flex gap-1.5">
              {(["all", "member", "guest"] as const).map((k) => (
                <Button
                  key={k}
                  type="button"
                  size="sm"
                  variant={kind === k ? "default" : "outline"}
                  onClick={() => setKind(k)}
                >
                  {k === "all"
                    ? t("filterAll")
                    : k === "member"
                      ? t("filterMembers")
                      : t("filterGuests")}
                </Button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {members.map((m) => (
              <Card key={m.id}>
                <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold">{m.full_name}</span>
                      {m.is_guest_profile && <Badge variant="preview">{t("guestBadge")}</Badge>}
                      {m.claim_code && (
                        <Badge variant="outline" className="font-mono">
                          {t("claimCodeLabel")}: {m.claim_code}
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {[m.email, m.phone, m.age_group, m.address].filter(Boolean).join(" • ")}
                    </p>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {(m.roles || []).map((r) => (
                        <Badge key={r.id} variant="sports" className="gap-1">
                          {r.role}
                          {r.scope_festival_id ? ` · ${eventName(r.scope_festival_id) || t("oneEvent")}` : ""}
                          {session.is_global_admin && (
                            <button
                              type="button"
                              onClick={() => handleRevokeRole(r.id)}
                              className="ml-1 text-[10px] underline"
                              title={t("revokeRole")}
                            >
                              ✕
                            </button>
                          )}
                        </Badge>
                      ))}
                    </div>
                  </div>

                  {session.is_global_admin && (
                    <div className="flex flex-wrap items-center gap-2">
                      {m.is_guest_profile ? (
                        <>
                          <select
                            value={mergeTargets[m.id] || ""}
                            onChange={(e) =>
                              setMergeTargets((prev) => ({ ...prev, [m.id]: e.target.value }))
                            }
                            className="h-10 rounded-lg border border-input bg-background px-2 text-xs"
                          >
                            <option value="">{t("selectTargetMember")}</option>
                            {nonGuestMembers.map((target) => (
                              <option key={target.id} value={target.id}>
                                {target.full_name} ({target.email})
                              </option>
                            ))}
                          </select>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => handleMergeGuest(m.id)}
                            disabled={!mergeTargets[m.id]}
                          >
                            <GitMerge className="h-3.5 w-3.5" />
                            {t("mergeConfirm")}
                          </Button>
                        </>
                      ) : (
                        <>
                          <select
                            value={selectedRole[m.id] || "SCORER"}
                            onChange={(e) =>
                              setSelectedRole((prev) => ({ ...prev, [m.id]: e.target.value }))
                            }
                            className="h-10 rounded-lg border border-input bg-background px-2 text-xs"
                          >
                            {ROLES.map((r) => (
                              <option key={r} value={r}>
                                {r}
                              </option>
                            ))}
                          </select>
                          {canBeLimitedToEvent(selectedRole[m.id] || "SCORER") && (
                            <select
                              aria-label={t("roleScope")}
                              value={selectedScope[m.id] || ""}
                              onChange={(e) =>
                                setSelectedScope((prev) => ({ ...prev, [m.id]: e.target.value }))
                              }
                              className="h-10 max-w-48 rounded-lg border border-input bg-background px-2 text-xs"
                            >
                              <option value="">{t("allEvents")}</option>
                              {events.map((ev) => (
                                <option key={ev.id} value={ev.id}>
                                  {t("onlyEvent", { name: eventName(ev.id) })}
                                </option>
                              ))}
                            </select>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => handleAssignRole(m.id)}
                          >
                            {t("assignRole")}
                          </Button>
                        </>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      ) : (
        /* Scorer-only Guest list (zero PII) */
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {guestsOnly.map((g) => (
            <Card key={g.id}>
              <CardContent className="flex items-center justify-between p-4">
                <div>
                  <p className="font-bold">{g.full_name}</p>
                  <p className="text-xs text-muted-foreground">{g.age_group}</p>
                </div>
                {g.claim_code && (
                  <Badge variant="preview" className="font-mono">
                    {g.claim_code}
                  </Badge>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
