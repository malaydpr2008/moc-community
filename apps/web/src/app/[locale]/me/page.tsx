"use client";

import * as React from "react";
import { Lock, LogOut, Ticket, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type SelfMemberProfile } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { BirthDateField } from "@/components/domain/birth-date-field";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { useSaveProblem } from "@/components/domain/use-save-problem";
import { FamilyCard } from "@/components/domain/events/family-card";
import { InningsFiguresCard } from "@/components/domain/events/innings-figures";
import { MedalsList } from "@/components/domain/events/medals-list";
import { MyEntriesCard } from "@/components/domain/events/my-entries-card";
import { PrivacyNoticeBanner } from "@/components/domain/privacy-notice-banner";
import { localDb, type LocalMemberRecord, type LocalPerformanceRecord } from "@/lib/offline/db";
import { normalizePhone } from "@/lib/members";
import { enqueueMemberMutation, saveAnswer } from "@/lib/offline/sync-client";
import { CHANGED_MEANWHILE } from "@/lib/seen";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { useSite } from "@/components/domain/site-provider";
import { VolunteerBox } from "@/components/domain/volunteers/volunteer-box";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { plainError } from "@/lib/connection";
import { compressReceiptImage } from "@/lib/events/image-compress";

export default function ProfilePage() {
  const t = useTranslations("profile");
  const tAuth = useTranslations("auth");
  const tJoin = useTranslations("join");
  const tPeople = useTranslations("people");
  const tCultural = useTranslations("cultural");
  const tTeams = useTranslations("teams");
  const tWin = useTranslations("winnersPage");
  const router = useRouter();
  const { session, isLoading, refreshSession, logout } = useAuth();
  const { syncNow, refreshLocalState } = useSync();
  const saveProblem = useSaveProblem();
  const { current } = useSite();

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

  /** A card joined to mine brings its entries into my own list. */
  const [linked, setLinked] = React.useState(0);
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

  /** The card the form was filled from, to notice when somebody else changes it meanwhile. */
  const shown = React.useRef<LocalMemberRecord | SelfMemberProfile | null>(null);
  const fillForm = React.useCallback((src: LocalMemberRecord | SelfMemberProfile) => {
    shown.current = src;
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
  }, []);

  React.useEffect(() => {
    const p = session.profile;
    if (!p) return;
    let active = true;
    void localDb.members.get(p.id).then((local) => {
      if (active) fillForm(local ?? p);
    });
    return () => {
      active = false;
    };
  }, [session.profile, fillForm]);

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
    // The server knows numbers only with the country code; people type ten digits.
    const number = normalizePhone(phone);
    if (number === null) {
      setMessage(null);
      setError(tJoin("problem.phone"));
      return;
    }
    setPhone(number);
    setBusy(true);
    setError(null);
    setMessage(null);

    const skills = skillsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      full_name: fullName,
      phone: number,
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
      const item = await enqueueMemberMutation({
        entityId: currentProfile.id,
        shown: shown.current,
        baseVersion: shown.current?.version ?? currentProfile.version ?? 1,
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
      await syncNow();
      const refused = await saveAnswer(item.mutation_id);
      await refreshLocalState();
      const now = await localDb.members.get(currentProfile.id);
      if (now && (!refused || refused === CHANGED_MEANWHILE)) fillForm(now);
      if (refused) return setError(saveProblem(refused));
      setSaves((n) => n + 1);
      setMessage(t("savedSuccess"));
    } catch {
      setError(t("saveFailed"));
    } finally {
      setBusy(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    // A small copy, as for the photos of entries: what the camera made is larger than what may come in.
    const photo = await compressReceiptImage(file, { maxDimension: 800 }).catch(() => file);
    const form = new FormData();
    form.append("avatar", photo);
    const res = await apiFetch<SelfMemberProfile>("/api/v1/me/avatar/", {
      method: "POST",
      body: form,
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.status === 400 ? t("photoRefused") : plainError(res));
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
    <div className="max-w-3xl space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{t("title")}</h1>
        </div>
        <Button type="button" variant="outline" onClick={handleSignOut}>
          <LogOut className="h-4 w-4" />
          {tAuth("signOut")}
        </Button>
      </div>

      {/* Spec 011: what I joined, with withdraw before the draw. */}
      <MyEntriesCard key={`entries-${linked}`} />

      {current?.festival?.slug && current.festival.volunteers_open && <VolunteerBox slug={current.festival.slug} />}

      <ChannelLine text="news" />

      <FamilyCard key={saves} hasPhone={phone.trim() !== ""} onLinked={() => setLinked((n) => n + 1)} />

      <section className="space-y-5 border-t border-border pt-6">
        <h2 className={SECTION_TITLE}>{t("details")}</h2>
        <PrivacyNoticeBanner />
        <div>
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
              <div className="min-w-0">
                <p className="break-words text-[17px] font-semibold">{session.profile.full_name}</p>
                <p className="break-all text-muted-foreground">{session.profile.email}</p>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {session.profile.roles && session.profile.roles.length > 0 ? (
                session.profile.roles.map((r) => (
                  <Badge key={r.id} variant="secondary" className="text-base">
                    {tPeople.has(`roles.${r.role}.name`) ? tPeople(`roles.${r.role}.name`) : r.role}
                  </Badge>
                ))
              ) : (
                <Badge variant="secondary" className="text-base">{t("memberRoleDefault")}</Badge>
              )}
            </div>
          </div>
        </div>

        <div className="space-y-5">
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
              className="border-l-[3px] border-destructive pl-3 text-base font-medium"
            >
              {error}
            </div>
          )}
          {message && (
            <div
              role="status"
              className="border-l-[3px] border-success pl-3 text-base font-medium"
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
                  type="tel"
                  autoComplete="tel"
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
                  className="flex h-12 w-full rounded-lg border border-input bg-background px-3 text-base text-foreground"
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
                  className="flex h-12 w-full rounded-lg border border-input bg-background px-3 text-base text-foreground"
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
                  className="flex h-12 w-full rounded-lg border border-input bg-background px-3 text-base text-foreground"
                >
                  <option value="en">English</option>
                  <option value="hi">हिन्दी</option>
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

            <div className="flex items-center justify-between gap-4 border-y border-border py-4">
              <div className="space-y-0.5">
                <Label htmlFor="directory-opt-in">{t("directoryOptInLabel")}</Label>
                <p className="text-base text-muted-foreground">{t("directoryOptInHint")}</p>
              </div>
              <Switch
                id="directory-opt-in"
                checked={directoryOptIn}
                onCheckedChange={setDirectoryOptIn}
                aria-label={t("directoryOptInLabel")}
              />
            </div>

            <div className="flex flex-wrap flex-row-reverse items-center justify-end gap-3 pt-2">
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
        </div>
      </section>

      {/* Spec 011 Part C: my medals. */}
      <section id="medals" className="scroll-mt-20 space-y-3 border-t border-border pt-6">
        <h2 className={SECTION_TITLE}>{tWin("myMedalsTitle")}</h2>
        <div className="space-y-4">
          <MedalsList memberId={session.profile.id} />
          <InningsFiguresCard memberId={session.profile.id} />
        </div>
      </section>

      {/* Spec 017: start a team, or run the ones you manage. */}
      <section className="space-y-3 border-t border-border pt-6">
        <h2 className={SECTION_TITLE}>{tTeams("myTeamsTitle")}</h2>
        <p className="text-muted-foreground">{tTeams("myTeamsDesc")}</p>
        <Button asChild variant="outline">
          <Link href="/work/teams">{tTeams("openMyTeams")}</Link>
        </Button>
      </section>

      {myPerformances.length > 0 && (
        <section id="entries" className="scroll-mt-20 space-y-3 border-t border-border pt-6">
          <h2 className={SECTION_TITLE}>{tCultural("myCulturalHistoryTitle")}</h2>
          <ul className="divide-y divide-border">
            {myPerformances.map((perf) => (
              <li key={perf.id} className="py-3">
                <p className="text-[17px] font-semibold">{perf.title_or_topic || perf.performer_name}</p>
                <p className="text-muted-foreground">
                  {[
                    perf.final_rank != null ? tCultural("rankBadge", { rank: perf.final_rank }) : "",
                    perf.award_label,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
