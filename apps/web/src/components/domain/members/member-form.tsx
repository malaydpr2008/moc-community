"use client";

import * as React from "react";
import { AlertTriangle, Check, UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch } from "@moc-community/api-client";

import { useSync } from "@/components/domain/sync-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Link } from "@/i18n/routing";
import { EMPTY_MEMBER, changedFields, normalizePhone, type MemberDraft, type MemberField } from "@/lib/members";
import { generateLocalClaimCode } from "@/lib/offline/claim-code";
import { localDb, type LocalMemberRecord } from "@/lib/offline/db";
import { enqueueMemberMutation, generateUuidV4 } from "@/lib/offline/sync-client";

type Match = {
  id: string;
  full_name: string;
  father_or_spouse_name?: string;
  village_unit?: string;
  district?: string;
  phone?: string;
  date_of_birth?: string | null;
  address?: string;
};

function localTodayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export type SavedCard = { id: string; full_name: string };

/** Spec 010: one short form to add or edit a member card. Saves on the phone first (works offline). */
export function MemberForm({
  card,
  onSaved,
}: {
  card?: LocalMemberRecord | null;
  onSaved?: (saved: SavedCard, addNext: boolean) => void;
}) {
  const t = useTranslations("register");
  const { isOnline, syncNow } = useSync();
  const initial = React.useMemo<MemberDraft>(() => {
    if (!card) return EMPTY_MEMBER;
    return {
      full_name: card.full_name ?? "",
      father_or_spouse_name: card.father_or_spouse_name ?? "",
      phone: card.phone ?? "",
      email: card.email ?? "",
      gender: card.gender ?? "",
      date_of_birth: card.date_of_birth ?? "",
      approx_age: card.approx_age != null ? String(card.approx_age) : "",
      village_unit: card.village_unit ?? "",
      district: card.district ?? "",
      address: card.address ?? "",
      work_occupation: card.work_occupation ?? "",
    };
  }, [card]);
  const [draft, setDraft] = React.useState<MemberDraft>(initial);
  const [matches, setMatches] = React.useState<Match[] | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [pendingNext, setPendingNext] = React.useState(false);
  const nameRef = React.useRef<HTMLInputElement>(null);

  React.useEffect(() => setDraft(initial), [initial]);

  const set = (key: MemberField) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    setDraft((d) => ({ ...d, [key]: e.target.value }));
    if (
      key === "phone" ||
      key === "full_name" ||
      key === "date_of_birth" ||
      key === "father_or_spouse_name" ||
      key === "village_unit" ||
      key === "district"
    ) {
      setMatches(null);
    }
  };

  function normalizeMatchText(value: string | null | undefined): string {
    return (value ?? "").trim().replace(/\s+/g, " ").toLowerCase();
  }

  async function findMatches(phone: string): Promise<Match[]> {
    const name = draft.full_name.trim();
    const dob = draft.date_of_birth;
    const father = draft.father_or_spouse_name.trim();
    const village = draft.village_unit.trim();
    const district = draft.district.trim();
    if (isOnline) {
      const qs = new URLSearchParams();
      if (phone) qs.set("phone", phone);
      if (name && (dob || father || village || district)) {
        qs.set("name", name);
        if (dob) qs.set("date_of_birth", dob);
        if (father) qs.set("father_or_spouse_name", father);
        if (village) qs.set("village_unit", village);
        if (district) qs.set("district", district);
      }
      if (card?.id) qs.set("exclude", card.id);
      if (!qs.has("phone") && !qs.has("name")) return [];
      const res = await apiFetch<Match[]>(`/api/v1/admin/members/check/?${qs.toString()}`);
      if (res.ok && res.data) return res.data;
    }
    // Offline: look in the cards this phone has downloaded.
    const normName = normalizeMatchText(name);
    const normFather = normalizeMatchText(father);
    const normVillage = normalizeMatchText(village);
    const normDistrict = normalizeMatchText(district);
    const all = await localDb.members.toArray();
    return all
      .filter((m) => m.id !== card?.id)
      .filter((m) => {
        if (phone && m.phone === phone) return true;
        if (!normName || normalizeMatchText(m.full_name) !== normName) return false;
        if (dob && m.date_of_birth === dob) return true;
        if (normFather && normalizeMatchText(m.father_or_spouse_name) === normFather) return true;
        if (normVillage && normalizeMatchText(m.village_unit) === normVillage) return true;
        if (normDistrict && normalizeMatchText(m.district) === normDistrict) return true;
        return false;
      })
      .slice(0, 5)
      .map((m) => ({
        id: m.id,
        full_name: m.full_name,
        father_or_spouse_name: m.father_or_spouse_name,
        village_unit: m.village_unit,
        district: m.district,
        phone: m.phone,
        date_of_birth: m.date_of_birth,
        address: m.address,
      }));
  }

  async function save(addNext: boolean, anyway = false) {
    setProblem(null);
    const name = draft.full_name.trim();
    if (!name) {
      setProblem(t("form.nameNeeded"));
      nameRef.current?.focus();
      return;
    }
    const phone = normalizePhone(draft.phone);
    if (phone === null) {
      setProblem(t("form.phoneWrong"));
      return;
    }
    const email = draft.email.trim().toLowerCase();
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setProblem(t("form.emailWrong"));
      return;
    }
    const approxStr = draft.approx_age.trim();
    const approxNum = approxStr ? Number(approxStr) : null;
    if (approxNum !== null && (!Number.isInteger(approxNum) || approxNum < 1 || approxNum > 120)) {
      setProblem(t("form.approxAgeWrong"));
      return;
    }
    setBusy(true);
    try {
      const clean: MemberDraft = { ...draft, full_name: name, phone, email };
      const localPatch = {
        ...clean,
        date_of_birth: clean.date_of_birth || null,
        approx_age: approxNum,
      };
      if (!anyway) {
        const found = await findMatches(phone);
        if (found.length) {
          setMatches(found);
          setPendingNext(addNext);
          return;
        }
      }
      let saved: SavedCard;
      if (card) {
        const payload = changedFields(initial, clean);
        if (Object.keys(payload).length) {
          await enqueueMemberMutation({
            entityId: card.id,
            baseVersion: card.version ?? 1,
            payload,
            localRecord: { ...card, ...localPatch },
            summary: t("form.summaryEdit", { name }),
          });
        }
        saved = { id: card.id, full_name: name };
      } else {
        const id = generateUuidV4();
        const payload: Record<string, unknown> = { is_guest_profile: true, claim_code: generateLocalClaimCode() };
        for (const [key, value] of Object.entries(clean)) {
          if (value) payload[key] = key === "approx_age" ? Number(value) : value;
        }
        await enqueueMemberMutation({
          entityId: id,
          baseVersion: 0,
          payload,
          localRecord: {
            id,
            ...localPatch,
            is_guest_profile: true,
            claim_code: payload.claim_code as string,
            directory_opt_in: false,
            version: 1,
            scope: "guest",
          },
          summary: t("form.summaryAdd", { name }),
        });
        saved = { id, full_name: name };
      }
      if (isOnline) void syncNow();
      setMatches(null);
      if (addNext && !card) {
        setDraft(EMPTY_MEMBER);
        nameRef.current?.focus();
      }
      onSaved?.(saved, addNext);
    } finally {
      setBusy(false);
    }
  }

  const field = "min-h-12 text-base";

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void save(false);
      }}
    >
      <div className="space-y-1.5">
        <Label htmlFor="m-name">
          {t("form.name")} <span className="text-destructive">*</span>
        </Label>
        <Input id="m-name" ref={nameRef} className={field} value={draft.full_name} onChange={set("full_name")} autoComplete="off" maxLength={150} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="m-father">{t("form.fatherName")}</Label>
        <Input id="m-father" className={field} value={draft.father_or_spouse_name} onChange={set("father_or_spouse_name")} maxLength={150} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="m-village">{t("form.villageUnit")}</Label>
          <Input id="m-village" className={field} value={draft.village_unit} onChange={set("village_unit")} maxLength={120} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-district">{t("form.district")}</Label>
          <Input id="m-district" className={field} value={draft.district} onChange={set("district")} maxLength={120} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-phone">{t("form.phone")}</Label>
          <Input id="m-phone" className={field} type="tel" inputMode="tel" value={draft.phone} onChange={set("phone")} placeholder="98765 43210" />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-email">{t("form.email")}</Label>
          <Input id="m-email" className={field} type="email" inputMode="email" value={draft.email} onChange={set("email")} disabled={Boolean(card && (card as { signed_in?: boolean }).signed_in)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-gender">{t("form.gender")}</Label>
          <select id="m-gender" value={draft.gender} onChange={set("gender")} className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base">
            <option value="">{t("form.choose")}</option>
            <option value="MALE">{t("gender.MALE")}</option>
            <option value="FEMALE">{t("gender.FEMALE")}</option>
            <option value="OTHER">{t("gender.OTHER")}</option>
          </select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-dob">{t("form.dateOfBirth")}</Label>
          <Input id="m-dob" className={field} type="date" value={draft.date_of_birth} onChange={set("date_of_birth")} max={localTodayIso()} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="m-approx-age">{t("form.approxAge")}</Label>
          <Input id="m-approx-age" className={field} type="number" min={1} max={120} value={draft.approx_age} onChange={set("approx_age")} />
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="m-address">{t("form.address")}</Label>
        <Textarea id="m-address" className="text-base" rows={2} value={draft.address} onChange={set("address")} maxLength={500} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="m-work">{t("form.occupation")}</Label>
        <Input id="m-work" className={field} value={draft.work_occupation} onChange={set("work_occupation")} maxLength={120} />
      </div>
      <p className="text-sm text-muted-foreground">{t("form.privateNote")}</p>

      {problem && <p role="alert" className="text-sm font-semibold text-destructive">{problem}</p>}

      {matches && matches.length > 0 && (
        <div role="alert" className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40">
          <p className="flex items-center gap-2 font-semibold text-amber-900 dark:text-amber-200">
            <AlertTriangle className="h-5 w-5" />
            {t("form.duplicate")}
          </p>
          <ul className="space-y-2">
            {matches.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-background p-3">
                <span>
                  <span className="font-semibold">{m.full_name}</span>
                  <span className="block text-sm text-muted-foreground">
                    {[
                      m.father_or_spouse_name,
                      m.village_unit,
                      m.district,
                      m.phone,
                      m.date_of_birth,
                      m.address,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
                <Link href={`/work/members/${m.id}`} className="inline-flex min-h-11 items-center rounded-lg border border-border px-3 text-sm font-semibold hover:border-primary">
                  {t("form.openExisting")}
                </Link>
              </li>
            ))}
          </ul>
          <Button type="button" variant="outline" disabled={busy} onClick={() => void save(pendingNext, true)}>
            {t("form.saveAnyway")}
          </Button>
        </div>
      )}

      <div className="flex flex-wrap gap-2 pt-2">
        <Button type="submit" size="lg" disabled={busy}>
          <Check className="h-4 w-4" />
          {t("form.save")}
        </Button>
        {!card && (
          <Button type="button" size="lg" variant="outline" disabled={busy} onClick={() => void save(true)}>
            <UserPlus className="h-4 w-4" />
            {t("form.saveAndNext")}
          </Button>
        )}
      </div>
    </form>
  );
}
