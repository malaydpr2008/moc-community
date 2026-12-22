"use client";

import * as React from "react";
import { Lock, LogOut, Shield, Ticket, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type SelfMemberProfile } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { BirthDateField } from "@/components/domain/birth-date-field";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { InningsFiguresCard } from "@/components/domain/events/innings-figures";
import { MedalsList } from "@/components/domain/events/medals-list";
import { MyEntriesCard } from "@/components/domain/events/my-entries-card";
import { MyInvoicesCard } from "@/components/domain/events/my-invoices-card";
import { PrivacyNoticeBanner } from "@/components/domain/privacy-notice-banner";
import { localDb, type LocalPerformanceRecord } from "@/lib/offline/db";
import { enqueueMemberMutation } from "@/lib/offline/sync-client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

export default function ProfilePage() {
  const t = useTranslations("profile");
  const tAuth = useTranslations("auth");
  const tSync = useTranslations("sync");
  const tCultural = useTranslations("cultural");
  const tTeams = useTranslations("teams");
  const tWin = useTranslations("winnersPage");
  const router = useRouter();
  const { session, isLoading, refreshSession, logout } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [myPerformances, setMyPerformances] = React.useState<LocalPerformanceRecord[]>([]);
  const [fullName, setFullName] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [dob, setDob] = React.useState("");
  const [approxAge, setApproxAge] = React.useState("");
  const [ageGroup, setAgeGroup] = React.useState("");
  const [gender, setGender] = React.useState("");
  const [address, setAddress] = React.useState("");
  const [workOccupation, setWorkOccupation] = React.useState("");
  const [skillsText, setSkillsText] = React.useState("");
  const [preferredLanguage, setPreferredLanguage] = React.useState<"en" | "hi">("en");
  const [directoryOptIn, setDirectoryOptIn] = React.useState(false);

  /** Saving a new phone number can bring up entries that carry it. */
  const [saves, setSaves] = React.useState(0);
  const [busy, setBusy] = React.useState(false);
  const [message, setMessage] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/me");
    }
  }, [isLoading, session.authenticated, router]);

  React.useEffect(() => {
    const p = session.profile;
    if (!p) return;
    let active = true;
    void (async () => {
      const localRec = await localDb.members.get(p.id);
      if (!active) return;
      const src = localRec ?? p;
      setFullName(src.full_name || "");
      setPhone(src.phone || "");
      setDob(src.date_of_birth || "");
      setApproxAge(!src.date_of_birth && src.approx_age ? String(src.approx_age) : "");
      setAgeGroup(src.age_group || "");
      setGender(src.gender || "");
      setAddress(src.address || "");
      setWorkOccupation(src.work_occupation || "");
      setSkillsText((src.skills_interests || []).join(", "));
      setPreferredLanguage((src.preferred_language as "en" | "hi") || "en");
      setDirectoryOptIn(Boolean(src.directory_opt_in));
    })();
    return () => {
      active = false;
    };
  }, [session.profile]);

  React.useEffect(() => {
    let active = true;
    async function loadMyCulturalHistory() {
      if (!session.profile?.id) return;
      const myRegs = await localDb.registrations
        .where("member_id")
        .equals(session.profile.id)
        .toArray();
      const regIds = myRegs.map((r) => r.id);
      if (regIds.length === 0) {
        if (active) setMyPerformances([]);
        return;
      }
      const perfs = await localDb.performances
        .where("registration_id")
        .anyOf(regIds)
        .toArray();
      if (active) setMyPerformances(perfs);
    }
    void loadMyCulturalHistory();
    return () => {
      active = false;
    };
  }, [session.profile?.id]);

  if (isLoading || !session.authenticated || !session.profile) {
    return null;
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const currentProfile = session.profile;
    if (!currentProfile) return;
    const years = approxAge.trim() ? Number(approxAge) : null;
    if (!dob && years !== null && !(Number.isInteger(years) && years >= 1 && years <= 120)) {
      setMessage(null);
      setError(t("ageInvalid"));
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);

    const skills = skillsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      full_name: fullName,
      phone,
      date_of_birth: dob || null,
      approx_age: dob ? null : years,
      age_group: ageGroup,
      gender,
      address,
      work_occupation: workOccupation,
      skills_interests: skills,
      preferred_language: preferredLanguage,
      directory_opt_in: directoryOptIn,
    };

    try {
      await enqueueMemberMutation({
        entityId: currentProfile.id,
        baseVersion: currentProfile.version ?? 1,
        payload,
        localRecord: {
          ...currentProfile,
          ...payload,
          id: currentProfile.id,
          scope: "self",
        },
        summary: `${fullName || currentProfile.full_name} (Profile)`,
      });
      await refreshLocalState();
      if (isOnline) {
        await syncNow();
        setSaves((n) => n + 1);
        setMessage(t("savedSuccess"));
      } else {
        setMessage(tSync("savedLocallyPending"));
      }
    } catch {
      setError("Could not save profile locally.");
    } finally {
      setBusy(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("avatar", file);
    const res = await apiFetch<SelfMemberProfile>("/api/v1/me/avatar/", {
      method: "POST",
      body: form,
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setMessage(t("savedSuccess"));
    await refreshSession();
  };

  const handleSignOut = async () => {
    const redirect = await logout();
    // the main site asks whether to sign out there too, then returns to our home page (spec 007)
    if (redirect) window.location.assign(redirect);
    else router.replace("/");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <Button type="button" variant="outline" onClick={handleSignOut}>
          <LogOut className="h-4 w-4" />
          {tAuth("signOut")}
        </Button>
      </div>

      <PrivacyNoticeBanner />

      {/* Spec 034: invoices first, two taps from the profile. */}
      <MyInvoicesCard key={saves} hasPhone={phone.trim() !== ""} />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {session.profile.avatar_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={session.profile.avatar_url}
                  alt={session.profile.full_name}
                  className="h-14 w-14 rounded-full border border-border object-cover"
                />
              ) : (
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-primary text-lg font-extrabold text-primary-foreground">
                  {(session.profile.full_name || "M").slice(0, 1).toUpperCase()}
                </div>
              )}
              <div>
                <CardTitle>{session.profile.full_name}</CardTitle>
                <CardDescription>{session.profile.email}</CardDescription>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {session.profile.roles && session.profile.roles.length > 0 ? (
                session.profile.roles.map((r) => (
                  <Badge key={r.id} variant="sports">
                    {r.role}
                  </Badge>
                ))
              ) : (
                <Badge variant="secondary">{t("memberRoleDefault")}</Badge>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-5">
          <div className="space-y-1.5">
            <Label htmlFor="avatar-upload">{t("avatarLabel")}</Label>
            <div className="flex items-center gap-3">
              <Input
                id="avatar-upload"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handleAvatarUpload}
                disabled={busy}
              />
              <Upload className="h-4 w-4 shrink-0 text-muted-foreground" />
            </div>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
            >
              {error}
            </div>
          )}
          {message && (
            <div
              role="status"
              className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
            >
              {message}
            </div>
          )}

          <form onSubmit={handleSave} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="full-name">{t("fullName")}</Label>
                <Input
                  id="full-name"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="phone" className="inline-flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5 text-muted-foreground" />
                  {t("phone")}
                </Label>
                <Input
                  id="phone"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+919876543210"
                />
              </div>

              <BirthDateField
                id="dob"
                label={t("dateOfBirth")}
                icon={<Lock className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />}
                value={dob}
                onChange={setDob}
                ageId="approx-age"
                age={approxAge}
                onAgeChange={setApproxAge}
              />

              <div className="space-y-1.5">
                <Label htmlFor="age-group">{t("ageGroup")}</Label>
                <select
                  id="age-group"
                  value={ageGroup}
                  onChange={(e) => setAgeGroup(e.target.value)}
                  className="flex h-11 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground"
                >
                  <option value="">{t("ageGroups.empty")}</option>
                  <option value="UNDER_12">{t("ageGroups.UNDER_12")}</option>
                  <option value="UNDER_16">{t("ageGroups.UNDER_16")}</option>
                  <option value="UNDER_19">{t("ageGroups.UNDER_19")}</option>
                  <option value="OPEN">{t("ageGroups.OPEN")}</option>
                  <option value="SENIOR_45_PLUS">{t("ageGroups.SENIOR_45_PLUS")}</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="gender" className="inline-flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5 text-muted-foreground" />
                  {t("gender")}
                </Label>
                <select
                  id="gender"
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="flex h-11 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground"
                >
                  <option value="">{t("genders.empty")}</option>
                  <option value="MALE">{t("genders.MALE")}</option>
                  <option value="FEMALE">{t("genders.FEMALE")}</option>
                  <option value="OTHER">{t("genders.OTHER")}</option>
                  <option value="PREFER_NOT_TO_SAY">{t("genders.PREFER_NOT_TO_SAY")}</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="work-occupation">{t("workOccupation")}</Label>
                <Input
                  id="work-occupation"
                  value={workOccupation}
                  onChange={(e) => setWorkOccupation(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="preferred-language">{t("preferredLanguage")}</Label>
                <select
                  id="preferred-language"
                  value={preferredLanguage}
                  onChange={(e) => setPreferredLanguage(e.target.value as "en" | "hi")}
                  className="flex h-11 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground"
                >
                  <option value="en">English (en)</option>
                  <option value="hi">हिन्दी (hi)</option>
                </select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="skills">{t("skillsInterests")}</Label>
              <Input
                id="skills"
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="address" className="inline-flex items-center gap-1.5">
                <Lock className="h-3.5 w-3.5 text-muted-foreground" />
                {t("address")}
              </Label>
              <Textarea
                id="address"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
              />
            </div>

            <div className="flex items-center justify-between gap-4 rounded-xl border border-border bg-background p-4">
              <div className="space-y-0.5">
                <Label htmlFor="directory-opt-in">{t("directoryOptInLabel")}</Label>
                <p className="text-xs text-muted-foreground">{t("directoryOptInHint")}</p>
              </div>
              <Switch
                id="directory-opt-in"
                checked={directoryOptIn}
                onCheckedChange={setDirectoryOptIn}
                aria-label={t("directoryOptInLabel")}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <Button asChild variant="outline">
                <Link href="/me/claim-profile">
                  <Ticket className="h-4 w-4" />
                  {t("claimGuestButton")}
                </Link>
              </Button>
              <Button type="submit" disabled={busy}>
                {busy ? t("saving") : t("saveProfile")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Spec 011: what I joined, with withdraw before the draw. */}
      <MyEntriesCard />

      {/* Spec 011 Part C: my medals. */}
      <Card id="medals" className="scroll-mt-20">
        <CardHeader>
          <CardTitle className="text-base">{tWin("myMedalsTitle")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <MedalsList memberId={session.profile.id} />
          <InningsFiguresCard memberId={session.profile.id} />
        </CardContent>
      </Card>

      {/* Spec 017: start a team, or run the ones you manage. */}
      <Card>
        <CardHeader className="flex-row items-center gap-3 space-y-0">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
            <Shield className="h-5 w-5" />
          </div>
          <div className="min-w-0 flex-1">
            <CardTitle className="text-base">{tTeams("myTeamsTitle")}</CardTitle>
            <CardDescription>{tTeams("myTeamsDesc")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Button asChild variant="outline" className="min-h-12">
            <Link href="/work/teams">{tTeams("openMyTeams")}</Link>
          </Button>
        </CardContent>
      </Card>

      {myPerformances.length > 0 && (
        <Card id="entries" className="scroll-mt-20 border-indigo-200 dark:border-indigo-900/60">
          <CardHeader>
            <CardTitle className="text-base">{tCultural("myCulturalHistoryTitle")}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {myPerformances.map((perf) => (
              <div
                key={perf.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-background p-3 text-sm"
              >
                <div>
                  <p className="font-semibold text-foreground">
                    #{perf.order_number} {perf.title_or_topic || perf.performer_name}
                  </p>
                  <p className="text-xs text-muted-foreground">{perf.status}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  {perf.final_rank != null && (
                    <Badge className="bg-indigo-600 text-white">
                      {tCultural("rankBadge", { rank: perf.final_rank })}
                    </Badge>
                  )}
                  {perf.award_label && (
                    <Badge className="bg-amber-500 text-stone-950">★ {perf.award_label}</Badge>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
