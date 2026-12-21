"use client";

import { apiFetch } from "@moc-community/api-client";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  MessageCircle,
  Phone,
  Search,
  Share2,
  UserPlus,
  Users,
} from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useEffect, useMemo, useState } from "react";

import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { Link } from "@/i18n/routing";
import {
  buildReceiptShareText,
  checkCategoryEligibility,
  computeAgeOn,
  computeCapCounts,
  hasPassed,
  intakeExtrasProblem,
  isCulturalModule,
  validateDobInput,
} from "@/lib/events/intake";
import {
  checkIntakeDuplicate,
  fetchIntakeOptions,
  type IntakeCategoryOption,
  type IntakeOptions,
  type IntakeReceipt,
} from "@/lib/events/intake-api";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type RequestType = "NEW" | "ADD_EVENTS" | "CORRECTION";
type PartnerMode = "NONE" | "NAMED" | "LOOKING";

interface SelectedItemState {
  partner_mode: PartnerMode;
  partner_name: string;
  partner_phone: string;
  performance_title: string;
}

function clampMode(raw: string | null): RequestType {
  const v = (raw || "").toUpperCase();
  if (v === "ADD_EVENTS" || v === "CORRECTION") return v;
  return "NEW";
}

function readOrCreateIdempotencyKey(slug: string): string {
  const storageKey = `intake_idem_${slug}`;
  if (typeof window !== "undefined") {
    try {
      const existing = window.sessionStorage.getItem(storageKey);
      if (existing) return existing;
      const fresh = generateUuidV4();
      window.sessionStorage.setItem(storageKey, fresh);
      return fresh;
    } catch {
      // sessionStorage unavailable
    }
  }
  return generateUuidV4();
}

function rotateIdempotencyKey(slug: string): string {
  const fresh = generateUuidV4();
  if (typeof window !== "undefined") {
    try {
      window.sessionStorage.setItem(`intake_idem_${slug}`, fresh);
    } catch {
      // ignore
    }
  }
  return fresh;
}

function EventPublicRegisterContent() {
  const params = useParams<{ slug: string }>();
  const search = useSearchParams();
  const modeParam = search.get("mode");
  const slug = String(params?.slug ?? "");
  const t = useTranslations("intake");
  const tCoord = useTranslations("coordinators");
  const locale = useLocale();

  const [options, setOptions] = useState<IntakeOptions | null | undefined>(undefined);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() =>
    readOrCreateIdempotencyKey(slug),
  );
  const [requestType, setRequestType] = useState<RequestType>(() => clampMode(modeParam));
  const [fullName, setFullName] = useState("");
  const [fatherName, setFatherName] = useState("");
  const [gender, setGender] = useState("");
  const [dobInput, setDobInput] = useState("");
  const [approxAge, setApproxAge] = useState("");
  const [villageUnit, setVillageUnit] = useState("");
  const [district, setDistrict] = useState("");
  const [phone, setPhone] = useState("");
  const [isOnBehalf, setIsOnBehalf] = useState(false);
  const [submittedByName, setSubmittedByName] = useState("");
  const [submittedByPhone, setSubmittedByPhone] = useState("");
  const [correctionNote, setCorrectionNote] = useState("");
  const [website, setWebsite] = useState("");
  const [selected, setSelected] = useState<Record<string, SelectedItemState>>({});
  const [customResponsesByMod, setCustomResponsesByMod] = useState<
    Record<string, Record<string, string>>
  >({});
  const [rulesAcceptedByMod, setRulesAcceptedByMod] = useState<Record<string, boolean>>({});
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set());

  const [dupWarning, setDupWarning] = useState(false);
  const [dupAck, setDupAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<IntakeReceipt | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setRequestType(clampMode(modeParam));
  }, [modeParam]);

  useEffect(() => {
    setIdempotencyKey(readOrCreateIdempotencyKey(slug));
    setSelected({});
    setExpandedIds(new Set());
    setReceipt(null);
    setDupWarning(false);
    setDupAck(false);
    setError(null);
  }, [slug]);

  useEffect(() => {
    let active = true;
    fetchIntakeOptions(slug)
      .then((res) => {
        if (!active) return;
        const data = res.ok && res.data ? res.data : null;
        setOptions(data);
        if (data) {
          setExpandedIds(data.modules.length === 1 ? new Set([data.modules[0].id]) : new Set());
        }
      })
      .catch(() => {
        if (!active) return;
        setOptions(null);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  const dobCheck = useMemo(() => validateDobInput(dobInput), [dobInput]);
  const effectiveAge = useMemo(() => {
    if (dobCheck.valid && dobCheck.iso) {
      return computeAgeOn(dobCheck.iso, options?.age_on);
    }
    const n = Number(approxAge.trim());
    return Number.isInteger(n) && n >= 1 && n <= 120 ? n : null;
  }, [dobCheck, approxAge, options?.age_on]);

  const capCounts = useMemo(
    () =>
      computeCapCounts(
        (options?.modules ?? []).filter((m) => m.counts_toward_cap !== false),
        Object.keys(selected),
        {
          max_sports_per_person: options?.festival.max_sports_per_person ?? null,
          max_cultural_per_person: options?.festival.max_cultural_per_person ?? null,
        },
      ),
    [options, selected],
  );

  const categoryToModuleId = useMemo(() => {
    const map = new Map<string, string>();
    for (const mod of options?.modules ?? []) {
      for (const cat of mod.categories) {
        map.set(cat.id, mod.id);
      }
    }
    return map;
  }, [options?.modules]);

  const formatCloseTime = (iso: string | null | undefined) => {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const toggleModule = (modId: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(modId)) next.delete(modId);
      else next.add(modId);
      return next;
    });
  };

  const toggleCategory = (cat: IntakeCategoryOption, modId: string) => {
    setError(null);
    const adding = !(cat.id in selected);
    if (adding) {
      setExpandedIds((prev) => {
        if (prev.has(modId)) return prev;
        const next = new Set(prev);
        next.add(modId);
        return next;
      });
    }
    setSelected((prev) => {
      const next = { ...prev };
      if (cat.id in next) {
        delete next[cat.id];
      } else {
        next[cat.id] = {
          partner_mode: cat.entry_type === "DOUBLES" ? "LOOKING" : "NONE",
          partner_name: "",
          partner_phone: "",
          performance_title: "",
        };
      }
      return next;
    });
  };

  const updateItem = (catId: string, patch: Partial<SelectedItemState>) => {
    if ("partner_name" in patch) setError(null);
    setSelected((prev) => ({
      ...prev,
      [catId]: { ...(prev[catId] ?? { partner_mode: "NONE", partner_name: "", partner_phone: "", performance_title: "" }), ...patch },
    }));
  };

  const handleCheckDuplicate = async (): Promise<boolean> => {
    if (requestType !== "NEW" || dupAck || fullName.trim().length < 3) return false;
    try {
      const res = await checkIntakeDuplicate(slug, {
        full_name: fullName.trim(),
        father_or_spouse_name: fatherName.trim(),
        village_unit: villageUnit.trim(),
        phone: phone.trim(),
      });
      if (res.ok && res.data?.possible_match) {
        setDupWarning(true);
        return true;
      }
      return false;
    } catch {
      return false;
    }
  };

  const doSubmit = async (skipDupCheck = false) => {
    setError(null);
    if (!fullName.trim()) {
      setError(t("error.nameRequired"));
      return;
    }
    if (!dobCheck.valid) {
      setError(t(`error.${dobCheck.error ?? "invalid_date"}`));
      return;
    }
    const approxNum = approxAge.trim() ? Number(approxAge.trim()) : null;
    if (approxNum !== null && (!Number.isInteger(approxNum) || approxNum < 1 || approxNum > 120)) {
      setError(t("error.invalidAge"));
      return;
    }
    const itemEntries = Object.entries(selected);
    if (requestType === "NEW" && itemEntries.length === 0) {
      setError(t("error.pickActivity"));
      return;
    }
    if (capCounts.sportsExceeded && capCounts.sportsLimit !== null) {
      setError(
        t("error.entryLimitSports", {
          limit: capCounts.sportsLimit,
          selected: capCounts.sportsCount,
        }),
      );
      return;
    }
    if (capCounts.culturalExceeded && capCounts.culturalLimit !== null) {
      setError(
        t("error.entryLimitCultural", {
          limit: capCounts.culturalLimit,
          selected: capCounts.culturalCount,
        }),
      );
      return;
    }
    for (const [, st] of itemEntries) {
      if (st.partner_mode === "NAMED" && !st.partner_name.trim()) {
        setError(t("error.partnerNameRequired"));
        return;
      }
    }

    // Validate per-activity custom intake prompts and mandatory rules declarations
    const selectedModuleIds = new Set<string>();
    for (const [catId] of itemEntries) {
      const mId = categoryToModuleId.get(catId);
      if (mId) selectedModuleIds.add(mId);
    }
    if (requestType !== "CORRECTION") {
      for (const mod of options?.modules ?? []) {
        if (!selectedModuleIds.has(mod.id)) continue;
        if (mod.is_registration_closed) {
          setError(t("activityClosedError"));
          return;
        }
        const problem = intakeExtrasProblem(
          mod.intake_prompts ?? [],
          customResponsesByMod[mod.id] ?? {},
          {
            required: Boolean(mod.rules_declaration_required),
            accepted: Boolean(rulesAcceptedByMod[mod.id]),
          },
        );
        if (problem) {
          setError(t(problem));
          return;
        }
      }
    }

    if (!skipDupCheck) {
      setBusy(true);
      let found = false;
      try {
        found = await handleCheckDuplicate();
      } catch {
        found = false;
      } finally {
        setBusy(false);
      }
      if (found) return;
    }

    setBusy(true);
    try {
      const res = await apiFetch<IntakeReceipt>(
        `/api/v1/festivals/${encodeURIComponent(slug)}/intake/`,
        {
          method: "POST",
          body: JSON.stringify({
            idempotency_key: idempotencyKey,
            website,
            request_type: requestType,
            full_name: fullName.trim(),
            father_or_spouse_name: fatherName.trim(),
            gender,
            date_of_birth: dobCheck.iso,
            approx_age: dobCheck.iso ? null : approxNum,
            village_unit: villageUnit.trim(),
            district: district.trim(),
            phone: phone.trim(),
            is_on_behalf: isOnBehalf,
            submitted_by_name: isOnBehalf ? submittedByName.trim() : "",
            submitted_by_phone: isOnBehalf ? submittedByPhone.trim() : "",
            correction_note: correctionNote.trim(),
            items: itemEntries.map(([category_id, st]) => {
              const modId = categoryToModuleId.get(category_id);
              const modAnswers = modId ? customResponsesByMod[modId] : undefined;
              const modAccepted = modId ? Boolean(rulesAcceptedByMod[modId]) : false;
              return {
                category_id,
                partner_mode: st.partner_mode,
                partner_name: st.partner_name.trim(),
                partner_phone: st.partner_phone.trim(),
                performance_title: st.performance_title.trim(),
                ...(modAnswers ? { custom_responses: modAnswers } : {}),
                ...(modAccepted ? { rules_declaration_accepted: true } : {}),
              };
            }),
          }),
        },
      );

      if (!res.ok || !res.data) {
        if (res.status === 429) {
          setError(t("error.rateLimited"));
          return;
        }
        const code = String(res.errorBody?.code ?? res.error ?? "failed");
        if (code === "activity_registration_closed") {
          setError(t("activityClosedError"));
          return;
        }
        if (code === "intake_prompt_required") {
          setError(t("promptRequiredError"));
          return;
        }
        if (code === "invalid_intake_prompt_value") {
          setError(t("promptInvalidValueError"));
          return;
        }
        if (code === "rules_declaration_required") {
          setError(t("rulesDeclarationRequiredError"));
          return;
        }
        if (code === "entry_limit_exceeded") {
          const body = res.errorBody as Record<string, unknown> | null | undefined;
          const bucket = String(body?.bucket ?? "").toLowerCase();
          const limit = Number(body?.limit ?? 0);
          const picked = Number(body?.selected ?? 0);
          if (bucket === "sports" && limit > 0) {
            setError(t("error.entryLimitSports", { limit, selected: picked }));
          } else if (bucket === "cultural" && limit > 0) {
            setError(t("error.entryLimitCultural", { limit, selected: picked }));
          } else {
            setError(t("error.entry_limit_exceeded"));
          }
          return;
        }
        setError(t.has(`error.${code}`) ? t(`error.${code}`) : t("error.failed"));
        return;
      }
      setIdempotencyKey(rotateIdempotencyKey(slug));
      setReceipt(res.data);
    } catch {
      setError(t("error.networkError"));
    } finally {
      setBusy(false);
    }
  };

  if (options === undefined) {
    return <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />;
  }

  if (!options) {
    return (
      <div className="mx-auto max-w-2xl rounded-xl border border-border bg-card p-6 text-center">
        <p className="text-base text-muted-foreground">{t("eventNotFound")}</p>
        <Link href="/events" className="mt-4 inline-flex min-h-12 items-center text-base font-semibold text-primary">
          {t("backToEvents")}
        </Link>
      </div>
    );
  }

  const eventTitle = pickField(locale, options.festival, "title");
  const feeInstructions = pickField(locale, options.festival, "fee_instructions");

  if (!options.festival.public_intake_open) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 rounded-xl border border-border bg-card p-6 text-center">
        <h1 className="font-heading text-2xl font-bold">{eventTitle}</h1>
        <p className="text-base font-medium text-foreground">{t("closedMessage")}</p>
        {hasPassed(options.festival.entries_close_at) && (
          <p className="text-base font-medium text-foreground">
            {t("closedOnLabel", { time: formatCloseTime(options.festival.entries_close_at) })}
          </p>
        )}
        <p className="text-base text-muted-foreground">{t("closedDescription")}</p>
        <div className="flex flex-wrap justify-center gap-3 pt-1">
          <Link
            href={`/events/${slug}/register/status`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground"
          >
            <Search className="h-5 w-5" />
            {t("checkStatus")}
          </Link>
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-5 text-base font-semibold hover:bg-muted"
          >
            <ArrowLeft className="h-5 w-5" />
            {t("backToEvent")}
          </Link>
        </div>
      </div>
    );
  }

  if (receipt) {
    const statusPath = `/${locale === "hi" ? "hi/" : ""}events/${slug}/register/status?code=${encodeURIComponent(receipt.reference_code)}`;
    const statusUrl =
      typeof window !== "undefined" ? `${window.location.origin}${statusPath}` : statusPath;
    const itemModuleLabel = (item: IntakeReceipt["items"][number]) =>
      locale === "hi" ? item.module_label_hi || item.module_label : item.module_label;
    const itemCategoryLabel = (item: IntakeReceipt["items"][number]) =>
      locale === "hi" ? item.category_label_hi || item.category_label : item.category_label;
    const shareText = buildReceiptShareText({
      eventTitle,
      referenceCode: receipt.reference_code,
      status: receipt.status,
      fullName: receipt.full_name,
      villageUnit: receipt.village_unit,
      activities: receipt.items.map((i) => `${itemModuleLabel(i)} — ${itemCategoryLabel(i)}`),
      statusUrl,
      locale,
    });
    const isAuto = receipt.status === "AUTO_ADDED";
    const onShare = async () => {
      if (typeof navigator !== "undefined" && navigator.share) {
        try {
          await navigator.share({ text: shareText });
          return;
        } catch {
          // fall through to copy
        }
      }
      try {
        await navigator.clipboard.writeText(shareText);
        setCopied(true);
      } catch {
        // ignore clipboard failure
      }
    };

    return (
      <div className="mx-auto max-w-xl space-y-5 rounded-2xl border border-border bg-card p-6">
        <div className="flex items-center gap-3">
          {isAuto ? (
            <CheckCircle2 className="h-8 w-8 shrink-0 text-emerald-600" />
          ) : (
            <ClipboardCheck className="h-8 w-8 shrink-0 text-amber-600" />
          )}
          <div>
            <h1 className="font-heading text-xl font-bold">{t("receiptTitle")}</h1>
            <p className="text-base text-muted-foreground">
              {isAuto ? t("statusAutoAdded") : t("statusWaiting")}
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-muted/40 p-4">
          <p className="text-sm text-muted-foreground">{t("referenceLabel")}</p>
          <p className="mt-1 font-mono text-2xl font-bold tracking-wider">{receipt.reference_code}</p>
          <p className="mt-2 text-base font-medium">
            {receipt.full_name}
            {receipt.village_unit ? ` · ${receipt.village_unit}` : ""}
          </p>
        </div>

        {receipt.items.length > 0 && (
          <ul className="space-y-2">
            {receipt.items.map((item, idx) => (
              <li
                key={`${item.module_label}-${item.category_label}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-4 py-3 text-base"
              >
                <span>
                  <strong>{itemModuleLabel(item)}</strong> — {itemCategoryLabel(item)}
                </span>
                {item.partner_mode === "LOOKING" && (
                  <span className="rounded-full bg-amber-100 px-3 py-1 text-sm font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                    {t("lookingForPartner")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={onShare}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
          >
            <Share2 className="h-5 w-5" />
            {copied ? t("copied") : t("shareReceipt")}
          </button>
          <Link
            href={`/events/${slug}/register/status?code=${encodeURIComponent(receipt.reference_code)}`}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border px-4 text-base font-semibold"
          >
            <Search className="h-5 w-5" />
            {t("checkStatus")}
          </Link>
        </div>

        <div className="flex flex-wrap justify-between gap-3 pt-2 text-base">
          <Link href={`/events/${slug}`} className="font-semibold text-primary underline">
            {t("backToEvent")}
          </Link>
          <button
            type="button"
            onClick={() => {
              setIdempotencyKey(rotateIdempotencyKey(slug));
              setReceipt(null);
              setFullName("");
              setFatherName("");
              setGender("");
              setDobInput("");
              setApproxAge("");
              setPhone("");
              setCorrectionNote("");
              setSelected({});
              setCustomResponsesByMod({});
              setRulesAcceptedByMod({});
              setExpandedIds(
                options.modules.length === 1 ? new Set([options.modules[0].id]) : new Set(),
              );
              setDupAck(false);
              setDupWarning(false);
              setError(null);
            }}
            className="font-semibold text-primary underline"
          >
            {t("registerAnother")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 pb-10">
      <div className="space-y-2">
        <Link
          href={`/events/${slug}`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" />
          {eventTitle}
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="font-heading text-2xl font-bold">{t("pageTitle")}</h1>
          <Link
            href={`/events/${slug}/register/status`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-medium hover:bg-muted"
          >
            <Search className="h-4 w-4" />
            {t("checkStatus")}
          </Link>
        </div>
        <p className="text-base text-muted-foreground">{t("pageSubtitle")}</p>
      </div>

      {/* Mode picker */}
      <div className="grid gap-2 sm:grid-cols-3">
        {(["NEW", "ADD_EVENTS", "CORRECTION"] as RequestType[]).map((mode) => (
          <button
            key={mode}
            type="button"
            onClick={() => {
              setRequestType(mode);
              setDupWarning(false);
            }}
            className={`min-h-12 rounded-xl border px-3 py-2 text-base font-semibold transition ${
              requestType === mode
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card hover:bg-muted"
            }`}
          >
            {t(`mode.${mode}`)}
          </button>
        ))}
      </div>

      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void doSubmit(false);
        }}
        className="space-y-6"
      >
        {/* Bot honeypot (hidden from humans) */}
        <input
          id="intake-website"
          type="text"
          name="website"
          tabIndex={-1}
          autoComplete="off"
          value={website}
          onChange={(e) => setWebsite(e.target.value)}
          className="hidden"
          aria-hidden="true"
        />

        {/* Participant details */}
        <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
          <h2 className="font-heading text-lg font-bold">{t("participantSection")}</h2>

          <label className="block space-y-1">
            <span className="text-base font-medium">{t("fullName")} *</span>
            <input
              id="intake-full-name"
              name="full_name"
              type="text"
              required
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                setDupAck(false);
                setDupWarning(false);
                setError(null);
              }}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-base font-medium">{t("fatherName")}</span>
            <input
              id="intake-father-name"
              name="father_or_spouse_name"
              type="text"
              value={fatherName}
              onChange={(e) => setFatherName(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
            <span className="block text-sm text-muted-foreground">{t("privateFieldHint")}</span>
          </label>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("villageUnit")}</span>
              <input
                id="intake-village-unit"
                name="village_unit"
                type="text"
                value={villageUnit}
                onChange={(e) => setVillageUnit(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
              <span className="block text-sm text-muted-foreground">{t("villagePublicHint")}</span>
            </label>
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("district")}</span>
              <input
                id="intake-district"
                name="district"
                type="text"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("gender")}</span>
              <select
                id="intake-gender"
                name="gender"
                value={gender}
                onChange={(e) => setGender(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              >
                <option value="">{t("genderSelect")}</option>
                <option value="MALE">{t("genderMale")}</option>
                <option value="FEMALE">{t("genderFemale")}</option>
                <option value="OTHER">{t("genderOther")}</option>
                <option value="PREFER_NOT_TO_SAY">{t("genderPreferNotToSay")}</option>
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("dob")}</span>
              <input
                id="intake-dob"
                name="date_of_birth"
                type="text"
                inputMode="numeric"
                placeholder="DD-MM-YYYY"
                value={dobInput}
                onChange={(e) => {
                  setDobInput(e.target.value);
                  setError(null);
                }}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
              {!dobCheck.valid && (
                <span className="block text-sm text-rose-600">
                  {t(`error.${dobCheck.error ?? "invalid_date"}`)}
                </span>
              )}
            </label>
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("approxAge")}</span>
              <input
                id="intake-approx-age"
                name="approx_age"
                type="number"
                min={1}
                max={120}
                value={approxAge}
                onChange={(e) => {
                  setApproxAge(e.target.value);
                  setError(null);
                }}
                disabled={Boolean(dobCheck.iso)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base disabled:opacity-50"
              />
            </label>
          </div>

          <label className="block space-y-1">
            <span className="text-base font-medium">{t("phone")}</span>
            <input
              id="intake-phone"
              name="phone"
              type="tel"
              inputMode="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
            <span className="block text-sm text-muted-foreground">{t("phonePrivateHint")}</span>
          </label>

          {/* On behalf of someone else */}
          <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-border bg-muted/30 px-4 py-2">
            <input
              id="intake-is-on-behalf"
              name="is_on_behalf"
              type="checkbox"
              checked={isOnBehalf}
              onChange={(e) => setIsOnBehalf(e.target.checked)}
              className="h-5 w-5"
            />
            <span className="text-base font-medium">{t("onBehalfToggle")}</span>
          </label>

          {isOnBehalf && (
            <div className="grid gap-4 rounded-lg border border-border bg-muted/20 p-4 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("submittedByName")}</span>
                <input
                  id="intake-submitted-by-name"
                  name="submitted_by_name"
                  type="text"
                  value={submittedByName}
                  onChange={(e) => setSubmittedByName(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("submittedByPhone")}</span>
                <input
                  id="intake-submitted-by-phone"
                  name="submitted_by_phone"
                  type="tel"
                  inputMode="tel"
                  value={submittedByPhone}
                  onChange={(e) => setSubmittedByPhone(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
            </div>
          )}
        </section>

        {/* Multi-event collapsible picker */}
        <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
          <h2 className="font-heading text-lg font-bold">{t("activitiesSection")}</h2>
          {feeInstructions && (
            <div className="space-y-1 rounded-xl border border-border bg-secondary/40 p-3.5 text-base">
              <p className="font-bold text-foreground">{t("feeInstructionsHeading")}</p>
              <p className="whitespace-pre-line break-words text-muted-foreground">{feeInstructions}</p>
            </div>
          )}
          {options.modules.length === 0 ? (
            <p className="text-base text-muted-foreground">{t("noActivities")}</p>
          ) : (
            <>
              {/* Prominent sticky live cap counter */}
              <div
                aria-live="polite"
                className="sticky top-[4.5rem] z-10 space-y-1.5 rounded-xl border border-border bg-card/95 p-3 shadow-sm backdrop-blur"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={cn(
                      "inline-flex min-h-9 items-center rounded-full px-3 text-sm font-bold",
                      capCounts.sportsExceeded
                        ? "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200"
                        : capCounts.sportsFull
                          ? "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-200"
                          : "bg-primary/10 text-primary",
                    )}
                  >
                    {capCounts.sportsLimit !== null
                      ? t("capSports", {
                          count: capCounts.sportsCount,
                          limit: capCounts.sportsLimit,
                        })
                      : t("capSportsUnlimited", { count: capCounts.sportsCount })}
                  </span>
                  <span
                    className={cn(
                      "inline-flex min-h-9 items-center rounded-full px-3 text-sm font-bold",
                      capCounts.culturalExceeded
                        ? "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200"
                        : capCounts.culturalFull
                          ? "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-200"
                          : "bg-violet-100 text-violet-900 dark:bg-violet-950/60 dark:text-violet-200",
                    )}
                  >
                    {capCounts.culturalLimit !== null
                      ? t("capCultural", {
                          count: capCounts.culturalCount,
                          limit: capCounts.culturalLimit,
                        })
                      : t("capCulturalUnlimited", { count: capCounts.culturalCount })}
                  </span>
                </div>
                {(capCounts.sportsFull || capCounts.culturalFull) && (
                  <p className="text-sm text-muted-foreground">{t("limitReachedHint")}</p>
                )}
              </div>

              <div className="space-y-3">
                {options.modules.map((mod) => {
                  const modName = pickField(locale, mod, "name");
                  const isCultural = isCulturalModule(mod);
                  const isStage =
                    mod.template_type === "JUDGE_RUBRIC" ||
                    mod.template_type === "PARTICIPATION";
                  const modSelectedCount = mod.categories.filter((c) => c.id in selected).length;
                  const modHasSelected = modSelectedCount > 0;
                  const modIsCapExempt = mod.counts_toward_cap === false;
                  const modIsClosed = Boolean(mod.is_registration_closed);
                  // An activity without its own deadline closes with the event.
                  const modClosesAt = mod.entries_close_at ?? options.festival.entries_close_at;
                  const modFee = Number(mod.entry_fee_amount ?? 0);
                  // Q1: A — keep sibling categories inside an already-selected activity enabled;
                  // cap-exempt modules never get blocked by the festival limit.
                  const modBlockedByCap =
                    !modIsCapExempt &&
                    !modHasSelected &&
                    (isCultural ? capCounts.culturalFull : capCounts.sportsFull);
                  const isExpanded = expandedIds.has(mod.id);
                  const panelId = `intake-module-panel-${mod.id}`;
                  const modPrompts = mod.intake_prompts ?? [];
                  const modRulesText = pickField(locale, mod, "rules_declaration_text");

                  return (
                    <div
                      key={mod.id}
                      className={cn(
                        "overflow-hidden rounded-xl border transition-colors",
                        modHasSelected
                          ? "border-primary/50 bg-primary/[0.02]"
                          : modBlockedByCap
                            ? "border-border bg-muted/20"
                            : "border-border bg-card",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => toggleModule(mod.id)}
                        aria-expanded={isExpanded}
                        aria-controls={panelId}
                        aria-label={
                          isExpanded
                            ? t("collapseActivity", { name: modName })
                            : t("expandActivity", { name: modName })
                        }
                        className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-muted/40"
                      >
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-heading text-base font-bold text-foreground">
                              {modName}
                            </span>
                            <span
                              className={cn(
                                "rounded-full px-2.5 py-0.5 text-sm font-semibold",
                                isCultural
                                  ? "bg-violet-100 text-violet-900 dark:bg-violet-950/60 dark:text-violet-200"
                                  : "bg-sky-100 text-sky-900 dark:bg-sky-950/60 dark:text-sky-200",
                              )}
                            >
                              {isCultural ? t("typeCultural") : t("typeSport")}
                            </span>
                            {modIsClosed && (
                              <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-base font-semibold text-rose-900 dark:bg-rose-950/60 dark:text-rose-200">
                                {t("activityClosedBadge")}
                              </span>
                            )}
                            <span
                              className={cn(
                                "rounded-full px-2.5 py-0.5 text-base font-semibold tabular-nums",
                                modFee > 0
                                  ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                                  : "bg-secondary text-secondary-foreground",
                              )}
                            >
                              {modFee > 0
                                ? t("entryFeeBadge", { amount: modFee })
                                : t("freeBadge")}
                            </span>
                            {modIsCapExempt && (
                              <span className="rounded-full bg-secondary px-2.5 py-0.5 text-base font-medium text-secondary-foreground">
                                {t("capExemptBadge")}
                              </span>
                            )}
                            {modSelectedCount > 0 && (
                              <span className="rounded-full bg-primary px-2.5 py-0.5 text-sm font-bold text-primary-foreground">
                                {t("selectedBadge", { count: modSelectedCount })}
                              </span>
                            )}
                            {modBlockedByCap && (
                              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                {t("limitReached")}
                              </span>
                            )}
                          </div>
                          <p className="text-base text-muted-foreground">
                            {mod.categories.length === 0
                              ? t("noGroupsOpenYet")
                              : t("groupsCount", { count: mod.categories.length })}
                            {modClosesAt && hasPassed(modClosesAt)
                              ? ` · ${t("closedOnLabel", { time: formatCloseTime(modClosesAt) })}`
                              : modClosesAt && !modIsClosed
                                ? ` · ${t("closesAtLabel", { time: formatCloseTime(modClosesAt) })}`
                                : ""}
                          </p>
                        </div>
                        <ChevronDown
                          className={cn(
                            "h-5 w-5 shrink-0 text-muted-foreground transition-transform duration-200",
                            isExpanded && "rotate-180",
                          )}
                          aria-hidden="true"
                        />
                      </button>

                      {isExpanded && (
                        <div id={panelId} className="space-y-2 border-t border-border p-4">
                          {modIsClosed && requestType !== "CORRECTION" && (
                            <p className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-2.5 text-base font-medium text-rose-900 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200">
                              {t("activityClosedHint")}
                            </p>
                          )}
                          {mod.categories.length === 0 ? (
                            <p className="rounded-lg bg-muted/40 px-3 py-3 text-base text-muted-foreground">
                              {t("noGroupsOpenYet")}
                            </p>
                          ) : (
                            mod.categories.map((cat) => {
                              const elig = checkCategoryEligibility({
                                age: effectiveAge,
                                gender,
                                category: cat,
                              });
                              const isChecked = cat.id in selected;
                              const hardBlocked =
                                elig.hardMismatch && !isChecked && requestType === "NEW";
                              const catBlockedByCap = !isChecked && modBlockedByCap;
                              const isClosedBlocked =
                                (!cat.registration_open && requestType === "NEW" && !isChecked) ||
                                (modIsClosed && requestType !== "CORRECTION" && !isChecked);
                              const isDisabled = hardBlocked || catBlockedByCap || isClosedBlocked;
                              const st = selected[cat.id];
                              const needsAgeWarn = elig.warnings.includes("missing_dob");

                              return (
                                <div key={cat.id} className="rounded-lg border border-border p-3">
                                  <label
                                    className={`flex min-h-12 items-start gap-3 ${
                                      isDisabled ? "cursor-not-allowed opacity-60" : "cursor-pointer"
                                    }`}
                                  >
                                    <input
                                      id={`intake-category-${cat.id}`}
                                      name={`category_${cat.id}`}
                                      type="checkbox"
                                      checked={isChecked}
                                      disabled={isDisabled}
                                      onChange={() => toggleCategory(cat, mod.id)}
                                      className="mt-1 h-5 w-5"
                                    />
                                    <div className="flex-1 space-y-1">
                                      <span className="block text-base font-semibold">
                                        {pickField(locale, cat, "name")}
                                      </span>
                                      <div className="flex flex-wrap gap-2 text-sm">
                                        {catBlockedByCap && (
                                          <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                            {t("limitReached")}
                                          </span>
                                        )}
                                        {!cat.registration_open && (
                                          <span className="rounded bg-stone-200 px-2 py-0.5 text-stone-800 dark:bg-stone-800 dark:text-stone-200">
                                            {t("categoryClosed")}
                                          </span>
                                        )}
                                        {cat.max_participants != null &&
                                          cat.active_count >= cat.max_participants && (
                                            <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                              {t("categoryFull")}
                                            </span>
                                          )}
                                        {elig.hardMismatch && (
                                          <span className="rounded bg-rose-100 px-2 py-0.5 text-rose-800 dark:bg-rose-950/60 dark:text-rose-200">
                                            {isChecked ? t("notEligibleChecked") : t("notEligible")}
                                          </span>
                                        )}
                                        {needsAgeWarn && !elig.hardMismatch && (
                                          <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                            {t("needsAgeCheck")}
                                          </span>
                                        )}
                                        {elig.warnings.includes("missing_gender") &&
                                          !elig.hardMismatch && (
                                            <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                              {t("missingGender")}
                                            </span>
                                          )}
                                        {cat.is_locked && (
                                          <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">
                                            {t("bracketLockedHint")}
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                  </label>

                                  {isChecked && cat.entry_type === "DOUBLES" && st && (
                                    <div className="mt-3 space-y-3 rounded-lg bg-muted/40 p-3">
                                      <div className="grid gap-2 sm:grid-cols-2">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            updateItem(cat.id, { partner_mode: "LOOKING" })
                                          }
                                          className={`flex min-h-12 items-center justify-center gap-2 rounded-lg border px-3 text-base font-medium ${
                                            st.partner_mode === "LOOKING"
                                              ? "border-primary bg-primary text-primary-foreground"
                                              : "border-border bg-card"
                                          }`}
                                        >
                                          <UserPlus className="h-4 w-4" />
                                          {t("lookingForPartner")}
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            updateItem(cat.id, { partner_mode: "NAMED" })
                                          }
                                          className={`flex min-h-12 items-center justify-center gap-2 rounded-lg border px-3 text-base font-medium ${
                                            st.partner_mode === "NAMED"
                                              ? "border-primary bg-primary text-primary-foreground"
                                              : "border-border bg-card"
                                          }`}
                                        >
                                          <Users className="h-4 w-4" />
                                          {t("havePartner")}
                                        </button>
                                      </div>
                                      {st.partner_mode === "NAMED" && (
                                        <div className="grid gap-3 sm:grid-cols-2">
                                          <input
                                            id={`intake-partner-name-${cat.id}`}
                                            name={`partner_name_${cat.id}`}
                                            type="text"
                                            placeholder={t("partnerName")}
                                            value={st.partner_name}
                                            onChange={(e) =>
                                              updateItem(cat.id, { partner_name: e.target.value })
                                            }
                                            className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                                          />
                                          <input
                                            id={`intake-partner-phone-${cat.id}`}
                                            name={`partner_phone_${cat.id}`}
                                            type="tel"
                                            inputMode="tel"
                                            placeholder={t("partnerPhoneOptional")}
                                            value={st.partner_phone}
                                            onChange={(e) =>
                                              updateItem(cat.id, { partner_phone: e.target.value })
                                            }
                                            className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                                          />
                                        </div>
                                      )}
                                    </div>
                                  )}

                                  {isChecked && isStage && st && (
                                    <input
                                      id={`intake-performance-title-${cat.id}`}
                                      name={`performance_title_${cat.id}`}
                                      type="text"
                                      placeholder={t("performanceTitlePlaceholder")}
                                      value={st.performance_title}
                                      onChange={(e) =>
                                        updateItem(cat.id, { performance_title: e.target.value })
                                      }
                                      className="mt-3 min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                                    />
                                  )}
                                </div>
                              );
                            })
                          )}

                          {modHasSelected && (
                            <IntakeExtrasFields
                              prompts={modPrompts}
                              answers={customResponsesByMod[mod.id] ?? {}}
                              onAnswer={(key, value) => {
                                setError(null);
                                setCustomResponsesByMod((prev) => ({
                                  ...prev,
                                  [mod.id]: { ...(prev[mod.id] ?? {}), [key]: value },
                                }));
                              }}
                              rulesRequired={mod.rules_declaration_required}
                              rulesText={modRulesText}
                              rulesAccepted={Boolean(rulesAcceptedByMod[mod.id])}
                              onRulesAccepted={(accepted) => {
                                setError(null);
                                setRulesAcceptedByMod((prev) => ({ ...prev, [mod.id]: accepted }));
                              }}
                            />
                          )}

                          {(mod.coordinators ?? []).length > 0 && (
                            <div className="mt-3 space-y-2 rounded-xl border border-border bg-secondary/20 p-3">
                              <p className="text-base font-bold text-foreground">
                                {tCoord("heading")}
                              </p>
                              <div className="grid gap-2 sm:grid-cols-2">
                                {(mod.coordinators ?? []).map((c, cIdx) => {
                                  const digits =
                                    c.show_phone && c.phone
                                      ? c.phone.replace(/\D/g, "")
                                      : "";
                                  const village = pickField(locale, c, "village_unit");
                                  return (
                                    <div
                                      key={`${c.name}-${cIdx}`}
                                      className="space-y-1.5 rounded-lg border border-border bg-background p-2.5 text-base"
                                    >
                                      <p className="font-semibold text-foreground">
                                        {pickField(locale, c, "name")}
                                        {pickField(locale, c, "role") ? (
                                          <span className="font-normal text-muted-foreground">
                                            {" "}
                                            · {pickField(locale, c, "role")}
                                          </span>
                                        ) : null}
                                      </p>
                                      {village ? (
                                        <p className="text-base text-muted-foreground">{village}</p>
                                      ) : null}
                                      {c.show_phone && c.phone ? (
                                        <div className="flex flex-wrap gap-2">
                                          <a
                                            href={`tel:${c.phone}`}
                                            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold hover:border-primary"
                                          >
                                            <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                                            {tCoord("callButton")}
                                          </a>
                                          {digits.length >= 10 ? (
                                            <a
                                              href={`https://wa.me/${digits.length === 10 ? `91${digits}` : digits}`}
                                              target="_blank"
                                              rel="noopener noreferrer"
                                              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold hover:border-primary"
                                            >
                                              <MessageCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                                              {tCoord("whatsappButton")}
                                            </a>
                                          ) : null}
                                        </div>
                                      ) : null}
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </section>

        {(requestType !== "NEW" || correctionNote) && (
          <section className="space-y-2 rounded-2xl border border-border bg-card p-5">
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("correctionNote")}</span>
              <textarea
                id="intake-correction-note"
                name="correction_note"
                rows={3}
                maxLength={1000}
                value={correctionNote}
                onChange={(e) => setCorrectionNote(e.target.value)}
                placeholder={t("correctionPlaceholder")}
                className="w-full rounded-lg border border-border bg-background p-3 text-base"
              />
            </label>
          </section>
        )}

        {dupWarning && (
          <div className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
            <p className="flex items-start gap-2 text-base font-semibold">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
              {t("duplicateWarning")}
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => {
                  setRequestType("ADD_EVENTS");
                  setDupWarning(false);
                }}
                className="min-h-12 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
              >
                {t("switchToAddEvents")}
              </button>
              <button
                type="button"
                onClick={() => {
                  setDupAck(true);
                  setDupWarning(false);
                  void doSubmit(true);
                }}
                className="min-h-12 rounded-lg border border-border bg-card px-4 text-base font-semibold text-foreground"
              >
                {t("submitAnyway")}
              </button>
            </div>
          </div>
        )}

        {error && (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-3 text-base font-medium text-rose-800 dark:bg-rose-950/40 dark:text-rose-200"
          >
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-primary px-6 text-base font-bold text-primary-foreground disabled:opacity-60"
        >
          {busy ? t("submitting") : t("submitButton")}
        </button>
      </form>
    </div>
  );
}

export default function EventPublicRegisterPage() {
  return (
    <Suspense fallback={<div className="h-64 animate-pulse rounded-xl border border-border bg-card" />}>
      <EventPublicRegisterContent />
    </Suspense>
  );
}
