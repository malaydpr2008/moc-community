"use client";

import { AlertTriangle, ArrowLeft, FileText, Search, WifiOff } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { FeeSummary } from "@/components/domain/events/signup/fee-summary";
import { GameCard } from "@/components/domain/events/signup/game-card";
import { SignupDone } from "@/components/domain/events/signup/signup-done";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import {
  computeAgeOn,
  computeCapCounts,
  hasPassed,
  intakeExtrasProblem,
  validateDobInput,
} from "@/lib/events/intake";
import {
  checkIntakeDuplicate,
  fetchIntakeOptions,
  submitIntake,
  type IntakeCategoryOption,
  type IntakeModuleOption,
  type IntakeOptions,
  type IntakeReceipt,
} from "@/lib/events/intake-api";
import { COMMUNITY_TIME_ZONE } from "@/lib/events/dates";
import {
  addKeptInvoice,
  draftHasAnswers,
  draftKey,
  keepKnownChoices,
  keptInvoicesKey,
  MAX_TEAM_PLAYERS,
  missingDetails,
  newChoice,
  parseDraft,
  parseKeptInvoices,
  signupFees,
  teamPlayerNames,
  type KeptInvoice,
  type RequiredDetail,
  type SignupChoice,
} from "@/lib/events/signup";
import { fetchMySheetStatus } from "@/lib/events/sheet-api";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type RequestType = "NEW" | "ADD_EVENTS" | "CORRECTION";

const EMPTY_FORM = {
  fullName: "",
  fatherName: "",
  gender: "",
  dob: "",
  approxAge: "",
  villageUnit: "",
  district: "",
  phone: "",
  email: "",
  submittedByName: "",
  submittedByPhone: "",
  correctionNote: "",
};
type FormState = typeof EMPTY_FORM;

const FIELD_ID: Record<RequiredDetail, string> = {
  father_or_spouse_name: "intake-father-name",
  village_unit: "intake-village-unit",
  phone: "intake-phone",
  age: "intake-dob",
  gender: "intake-gender",
};

const INPUT =
  "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base disabled:opacity-60 aria-[invalid=true]:border-rose-500";

function clampMode(raw: string | null): RequestType {
  const v = (raw || "").toUpperCase();
  return v === "ADD_EVENTS" || v === "CORRECTION" ? v : "NEW";
}

function readStore(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStore(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Private browsing or a full phone: the form still works, it just isn't kept.
  }
}

function Field({
  label,
  hint,
  required,
  children,
}: {
  label: string;
  hint?: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-base font-medium">
        {label}
        {required ? " *" : ""}
      </span>
      {children}
      {hint && <span className="block text-base text-muted-foreground">{hint}</span>}
    </label>
  );
}

/** The public sign-up (specs 023, 028 and 032). It needs no account, and keeps unsent answers. */
export function SignupForm({ slug }: { slug: string }) {
  const search = useSearchParams();
  const modeParam = search.get("mode");
  const t = useTranslations("intake");
  const ts = useTranslations("signup");
  const locale = useLocale();
  const { isOnline } = useSync();
  const { session } = useAuth();
  const profile = session.authenticated ? session.profile : null;

  const [options, setOptions] = useState<IntakeOptions | null | undefined>(undefined);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attemptKey, setAttemptKey] = useState("");
  const [requestType, setRequestType] = useState<RequestType>(() => clampMode(modeParam));
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [isOnBehalf, setIsOnBehalf] = useState(false);
  const [forSelf, setForSelf] = useState(false);
  const [website, setWebsite] = useState("");
  const [selected, setSelected] = useState<Record<string, SignupChoice>>({});
  const [answers, setAnswers] = useState<Record<string, Record<string, string>>>({});
  const [rules, setRules] = useState<Record<string, boolean>>({});
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [restored, setRestored] = useState(false);
  const [askClear, setAskClear] = useState(false);
  const [kept, setKept] = useState<KeptInvoice[]>([]);

  const [dupWarning, setDupWarning] = useState(false);
  const [dupAck, setDupAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [badFields, setBadFields] = useState<RequiredDetail[]>([]);
  const [receipt, setReceipt] = useState<IntakeReceipt | null>(null);
  const sending = useRef(false);
  const askedAboutSelf = useRef(false);

  // Spec 035: only the server knows whether the signed-in person owes a fee. It is never stored.
  const profileId = profile?.id;
  const [ownNoFee, setOwnNoFee] = useState(false);
  useEffect(() => {
    let current = true;
    setOwnNoFee(false);
    if (!profileId) return;
    void fetchMySheetStatus(slug)
      .then((res) => {
        if (current && res.ok) setOwnNoFee(Boolean(res.data?.no_fee));
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [slug, profileId]);

  const isCorrection = requestType === "CORRECTION";

  useEffect(() => setRequestType(clampMode(modeParam)), [modeParam]);

  const set = (patch: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...patch }));
    setError(null);
    setBadFields([]);
  };

  // Bring back what was typed before the page closed, then ask the server what is open.
  const loadOptions = useCallback(async () => {
    setOptions(undefined);
    setLoadFailed(false);
    const res = await fetchIntakeOptions(slug).catch(() => null);
    if (!res || (!res.ok && res.status !== 404)) {
      setLoadFailed(true);
      setOptions(null);
      return;
    }
    const data = res.data;
    setOptions(data);
    if (!data) return;
    const known = new Set(data.modules.flatMap((m) => m.categories.map((c) => c.id)));
    setSelected((prev) => keepKnownChoices(prev, known));
    if (data.modules.length === 1) setExpanded(new Set([data.modules[0].id]));
  }, [slug]);

  useEffect(() => {
    const draft = parseDraft(readStore(draftKey(slug)));
    setAttemptKey(draft?.key ?? generateUuidV4());
    if (draft) {
      setForm({ ...EMPTY_FORM, ...draft.form });
      setIsOnBehalf(draft.onBehalf);
      setForSelf(draft.forSelf);
      setSelected(draft.selected);
      setAnswers(draft.answers);
      setRules(draft.rules);
      setRestored(true);
      askedAboutSelf.current = true;
    }
    setKept(parseKeptInvoices(readStore(keptInvoicesKey(slug))));
    void loadOptions();
  }, [slug, loadOptions]);

  useEffect(() => {
    if (!attemptKey || receipt) return;
    const timer = window.setTimeout(() => {
      const draft = {
        savedAt: Date.now(),
        key: attemptKey,
        form: form as Record<string, string>,
        onBehalf: isOnBehalf,
        forSelf,
        selected,
        answers,
        rules,
      };
      writeStore(draftKey(slug), draftHasAnswers(draft) ? JSON.stringify(draft) : null);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [slug, attemptKey, receipt, form, isOnBehalf, forSelf, selected, answers, rules]);

  const fillFromProfile = useCallback(() => {
    if (!profile) return;
    const [y, m, d] = (profile.date_of_birth ?? "").split("-");
    setForm((prev) => ({
      ...prev,
      fullName: profile.full_name ?? "",
      fatherName: profile.father_or_spouse_name ?? "",
      gender: profile.gender ?? "",
      dob: y && m && d ? `${d}-${m}-${y}` : "",
      approxAge: profile.approx_age ? String(profile.approx_age) : "",
      villageUnit: profile.village_unit ?? "",
      district: profile.district ?? "",
      phone: profile.phone ?? "",
    }));
    setForSelf(true);
    setIsOnBehalf(false);
  }, [profile]);

  // FR-023: a signed-in member starts as themselves and can switch to someone else.
  useEffect(() => {
    if (!profile || askedAboutSelf.current) return;
    askedAboutSelf.current = true;
    if (profile.full_name) fillFromProfile();
  }, [profile, fillFromProfile]);

  const clearPerson = (keepHome: boolean) => {
    setForm((prev) => ({
      ...EMPTY_FORM,
      ...(keepHome
        ? {
            villageUnit: prev.villageUnit,
            district: prev.district,
            submittedByName: prev.submittedByName,
            submittedByPhone: prev.submittedByPhone,
          }
        : {}),
    }));
    setForSelf(false);
  };

  const startAgain = (keepHome: boolean) => {
    writeStore(draftKey(slug), null);
    setAttemptKey(generateUuidV4());
    clearPerson(keepHome);
    if (!keepHome) setIsOnBehalf(false);
    setSelected({});
    setAnswers({});
    setRules({});
    setExpanded(options?.modules.length === 1 ? new Set([options.modules[0].id]) : new Set());
    setReceipt(null);
    setRestored(false);
    setAskClear(false);
    setDupAck(false);
    setDupWarning(false);
    setError(null);
    setBadFields([]);
    window.scrollTo({ top: 0 });
  };

  const dobCheck = useMemo(() => validateDobInput(form.dob), [form.dob]);
  const age = useMemo(() => {
    if (dobCheck.valid && dobCheck.iso) return computeAgeOn(dobCheck.iso, options?.age_on);
    const n = Number(form.approxAge.trim());
    return Number.isInteger(n) && n >= 1 && n <= 120 ? n : null;
  }, [dobCheck, form.approxAge, options?.age_on]);

  // Only the groups being played: closed ones are for corrections alone (FR-015).
  const modules = useMemo(() => {
    const all = options?.modules ?? [];
    if (isCorrection) return all;
    return all
      .map((m) => ({ ...m, categories: m.categories.filter((c) => c.registration_open) }))
      .filter((m) => m.categories.length > 0);
  }, [options, isCorrection]);

  const caps = useMemo(
    () =>
      computeCapCounts(
        modules.filter((m) => m.counts_toward_cap !== false && m.kind !== "FUN"),
        Object.keys(selected),
        options?.festival,
      ),
    [modules, options?.festival, selected],
  );
  const fees = useMemo(
    () => signupFees(modules, selected, form.fullName, ownNoFee && forSelf),
    [modules, selected, form.fullName, ownNoFee, forSelf],
  );
  const chosenGroups = useMemo(
    () => modules.flatMap((m) => m.categories).filter((c) => c.id in selected),
    [modules, selected],
  );
  const moduleOfGroup = useMemo(
    () => new Map(modules.flatMap((m) => m.categories.map((c) => [c.id, m] as const))),
    [modules],
  );

  const formatTime = (iso: string) => {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const tag = locale === "hi" ? "hi-IN" : "en-IN";
    const hour = new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: COMMUNITY_TIME_ZONE,
    }).format(d);
    // A last date is the whole day, so its hour says nothing.
    return d.toLocaleString(tag, {
      day: "numeric",
      month: "long",
      timeZone: COMMUNITY_TIME_ZONE,
      ...(hour === "23:59" ? {} : { hour: "numeric", minute: "2-digit" }),
    });
  };

  const toggleGroup = (cat: IntakeCategoryOption) => {
    setError(null);
    setSelected((prev) => {
      if (!(cat.id in prev)) return { ...prev, [cat.id]: newChoice(cat.entry_type) };
      const next = { ...prev };
      delete next[cat.id];
      return next;
    });
  };

  const fail = (message: string, fields: RequiredDetail[] = [], focusId?: string) => {
    setError(message);
    setBadFields(fields);
    const id = focusId ?? (fields[0] ? FIELD_ID[fields[0]] : null);
    if (id) document.getElementById(id)?.focus();
  };

  const missingText = (fields: RequiredDetail[]) =>
    ts("missing", { list: fields.map((f) => ts(`detail.${f}`)).join(", ") });

  /** The first thing to fix, or null when the form can be sent. */
  const findProblem = (): (() => void) | null => {
    if (!form.fullName.trim()) {
      return () => fail(t("error.nameRequired"), [], "intake-full-name");
    }
    if (!dobCheck.valid) {
      return () => fail(t(`error.${dobCheck.error ?? "invalid_date"}`), [], "intake-dob");
    }
    const typedAge = form.approxAge.trim();
    if (typedAge && !dobCheck.iso && age === null) {
      return () => fail(t("error.invalidAge"), [], "intake-approx-age");
    }
    if (isCorrection) return null;
    if (chosenGroups.length === 0) return () => fail(t("error.pickActivity"));
    const missing = missingDetails(
      {
        fatherName: form.fatherName,
        villageUnit: form.villageUnit,
        phone: form.phone,
        submittedByPhone: isOnBehalf ? form.submittedByPhone : "",
        age,
        gender: form.gender,
      },
      chosenGroups,
    );
    if (missing.length > 0) return () => fail(missingText(missing), missing);
    if (caps.sportsExceeded && caps.sportsLimit !== null) {
      const values = { limit: caps.sportsLimit, selected: caps.sportsCount };
      return () => fail(t("error.entryLimitSports", values));
    }
    if (caps.culturalExceeded && caps.culturalLimit !== null) {
      const values = { limit: caps.culturalLimit, selected: caps.culturalCount };
      return () => fail(t("error.entryLimitCultural", values));
    }
    if (caps.totalExceeded && caps.totalLimit !== null) {
      const values = { limit: caps.totalLimit, selected: caps.totalCount };
      return () => fail(t("error.entryLimitTotal", values));
    }
    for (const cat of chosenGroups) {
      const choice = selected[cat.id];
      if (choice.partner_mode === "NAMED" && !choice.partner_name.trim()) {
        return () => fail(t("error.partnerNameRequired"), [], `intake-partner-name-${cat.id}`);
      }
      if (choice.team_mode === "HAVE_TEAM") {
        const count = teamPlayerNames(choice.team_players, form.fullName).length;
        if (!choice.team_name.trim()) {
          return () => fail(t("error.team_name_required"), [], `intake-team-name-${cat.id}`);
        }
        if (count === 0 || count > MAX_TEAM_PLAYERS) {
          const code = count === 0 ? "team_players_required" : "team_too_big";
          return () =>
            fail(t(`error.${code}`, { limit: MAX_TEAM_PLAYERS }), [], `intake-team-players-${cat.id}`);
        }
      }
    }
    for (const mod of modules) {
      if (!mod.categories.some((c) => c.id in selected)) continue;
      if (mod.intake_state === "CLOSED") return () => fail(t("activityClosedError"));
      const problem = intakeExtrasProblem(mod.intake_prompts ?? [], answers[mod.id] ?? {}, {
        required: Boolean(mod.rules_declaration_required),
        accepted: Boolean(rules[mod.id]),
      });
      if (problem) {
        return () => {
          setExpanded((prev) => new Set(prev).add(mod.id));
          fail(`${pickField(locale, mod, "name")}: ${t(problem)}`);
        };
      }
    }
    return null;
  };

  const explain = (code: string, body: Record<string, unknown> | null | undefined) => {
    if (code === "details_required") {
      const fields = (Array.isArray(body?.fields) ? body.fields : []).filter(
        (f): f is RequiredDetail => typeof f === "string" && f in FIELD_ID,
      );
      return fail(missingText(fields), fields);
    }
    if (code === "activity_registration_closed") return fail(t("activityClosedError"));
    if (code === "intake_prompt_required") return fail(t("promptRequiredError"));
    if (code === "invalid_intake_prompt_value") return fail(t("promptInvalidValueError"));
    if (code === "rules_declaration_required") return fail(t("rulesDeclarationRequiredError"));
    if (code === "entry_limit_exceeded") {
      const limit = Number(body?.limit ?? 0);
      const picked = Number(body?.selected ?? 0);
      const bucket = String(body?.bucket ?? "").toLowerCase();
      if (limit > 0 && bucket === "sports") {
        return fail(t("error.entryLimitSports", { limit, selected: picked }));
      }
      if (limit > 0 && bucket === "cultural") {
        return fail(t("error.entryLimitCultural", { limit, selected: picked }));
      }
      if (limit > 0 && bucket === "total") {
        return fail(t("error.entryLimitTotal", { limit, selected: picked }));
      }
    }
    if (code === "team_too_big") {
      return fail(t("error.team_too_big", { limit: Number(body?.limit ?? MAX_TEAM_PLAYERS) }));
    }
    return fail(t.has(`error.${code}`) ? t(`error.${code}`) : t("error.failed"));
  };

  const send = async (skipDuplicateCheck: boolean) => {
    if (sending.current) return;
    setError(null);
    setBadFields([]);
    const problem = findProblem();
    if (problem) return problem();
    if (!isOnline) return fail(ts("offlineSend"));

    sending.current = true;
    setBusy(true);
    try {
      if (!skipDuplicateCheck && requestType === "NEW" && !dupAck && !forSelf) {
        const res = await checkIntakeDuplicate(slug, {
          full_name: form.fullName.trim(),
          father_or_spouse_name: form.fatherName.trim(),
          village_unit: form.villageUnit.trim(),
          phone: form.phone.trim(),
        }).catch(() => null);
        if (res?.ok && res.data?.possible_match) {
          setDupWarning(true);
          return;
        }
      }
      const res = await submitIntake(slug, {
        idempotency_key: attemptKey,
        website,
        request_type: requestType,
        full_name: form.fullName.trim(),
        father_or_spouse_name: form.fatherName.trim(),
        gender: form.gender,
        date_of_birth: dobCheck.iso,
        approx_age: dobCheck.iso ? null : age,
        village_unit: form.villageUnit.trim(),
        district: form.district.trim(),
        phone: form.phone.trim(),
        email: forSelf && profile ? "" : form.email.trim(),
        is_on_behalf: isOnBehalf,
        for_self: Boolean(forSelf && profile),
        submitted_by_name: isOnBehalf ? form.submittedByName.trim() : "",
        submitted_by_phone: isOnBehalf ? form.submittedByPhone.trim() : "",
        correction_note: form.correctionNote.trim(),
        items: chosenGroups.map((cat) => {
          const choice = selected[cat.id];
          const modId = moduleOfGroup.get(cat.id)?.id ?? "";
          const hasTeam = choice.team_mode === "HAVE_TEAM";
          return {
            category_id: cat.id,
            partner_mode: choice.partner_mode,
            partner_name: choice.partner_name.trim(),
            partner_phone: choice.partner_phone.trim(),
            performance_title: choice.performance_title.trim(),
            team_mode: choice.team_mode,
            team_name: hasTeam ? choice.team_name.trim() : "",
            team_players: hasTeam ? teamPlayerNames(choice.team_players, form.fullName) : [],
            ...(answers[modId] ? { custom_responses: answers[modId] } : {}),
            ...(rules[modId] ? { rules_declaration_accepted: true } : {}),
          };
        }),
      });
      if (!res.ok || !res.data) {
        if (res.status === 429) return fail(t("error.rateLimited"));
        return explain(String(res.errorBody?.code ?? "failed"), res.errorBody);
      }
      // Only now is it saved: the answers may leave the phone, and the next sign-up gets a new key.
      writeStore(draftKey(slug), null);
      setReceipt(res.data);
      setRestored(false);
      if (res.data.invoice) {
        const list = addKeptInvoice(parseKeptInvoices(readStore(keptInvoicesKey(slug))), {
          // The number that opens the status page; the invoice itself needs a sign-in.
          number: res.data.reference_code,
          name: res.data.full_name,
        });
        writeStore(keptInvoicesKey(slug), JSON.stringify(list));
        setKept(list);
      }
    } catch {
      // The reply was lost, but the sign-up may be saved. The same key makes sending again safe.
      fail(ts("lostReply"));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };

  if (options === undefined) {
    return <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />;
  }

  if (!options) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 rounded-xl border border-border bg-card p-6 text-center">
        <p className="text-base">{loadFailed ? ts("loadFailed") : t("eventNotFound")}</p>
        {loadFailed ? (
          <button
            type="button"
            onClick={() => void loadOptions()}
            className="min-h-12 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground"
          >
            {ts("tryAgain")}
          </button>
        ) : (
          <Link href="/events" className="inline-flex min-h-12 items-center text-base font-semibold text-primary">
            {t("backToEvents")}
          </Link>
        )}
      </div>
    );
  }

  if (receipt) {
    return (
      <SignupDone
        slug={slug}
        receipt={receipt}
        mine={forSelf}
        signedIn={Boolean(profile)}
        onAnother={() => startAgain(true)}
      />
    );
  }

  const eventTitle = pickField(locale, options.festival, "title");
  const state = options.festival.intake_state;

  const keptList = kept.length > 0 && (
    <section className="space-y-2 rounded-2xl border border-border bg-card p-4">
      <h2 className="text-base font-bold">{ts("keptHeading")}</h2>
      {kept.map((item) => (
        <Link
          key={item.number}
          href={`/events/${slug}/register/status?code=${encodeURIComponent(item.number)}`}
          className="flex min-h-12 items-center gap-2 rounded-lg border border-border px-3 text-base font-semibold hover:border-primary"
        >
          <FileText className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span className="min-w-0 break-words">
            {item.name} · <span className="font-mono">{item.number}</span>
          </span>
        </Link>
      ))}
      <button
        type="button"
        onClick={() => {
          writeStore(keptInvoicesKey(slug), null);
          setKept([]);
        }}
        className="min-h-12 text-base font-semibold text-muted-foreground underline"
      >
        {ts("keptRemove")}
      </button>
    </section>
  );

  if (state === "CLOSED" || state === "NOT_YET") {
    const opensAt = options.festival.entries_open_at;
    const closesAt = options.festival.entries_close_at;
    return (
      <div className="mx-auto max-w-2xl space-y-5">
        <div className="space-y-4 rounded-xl border border-border bg-card p-6 text-center">
          <h1 className="font-heading text-2xl font-bold">{eventTitle}</h1>
          <p className="text-base font-medium">
            {state === "NOT_YET" && opensAt
              ? ts("notYet", { time: formatTime(opensAt) })
              : t("closedMessage")}
          </p>
          {state === "CLOSED" && closesAt && hasPassed(closesAt) && (
            <p className="text-base">{t("closedOnLabel", { time: formatTime(closesAt) })}</p>
          )}
          <div className="flex flex-wrap justify-center gap-3 pt-1">
            <Link
              href={`/events/${slug}/register/status`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground"
            >
              <Search className="h-5 w-5" aria-hidden="true" />
              {t("checkStatus")}
            </Link>
            <Link
              href={`/events/${slug}`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-5 text-base font-semibold hover:bg-muted"
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
              {t("backToEvent")}
            </Link>
          </div>
        </div>
        {keptList}
      </div>
    );
  }

  const fun = (m: IntakeModuleOption) => m.kind === "FUN";
  const sections = [
    { key: "main", list: modules.filter((m) => !fun(m) && !m.is_cultural) },
    { key: "fun", list: modules.filter(fun) },
    { key: "cultural", list: modules.filter((m) => !fun(m) && m.is_cultural) },
  ].filter((s) => s.list.length > 0);
  const bad = (field: RequiredDetail) => badFields.includes(field);
  const needs = missingDetails(
    { fatherName: "x", villageUnit: "x", phone: "x", submittedByPhone: "", age: null, gender: "" },
    chosenGroups,
  );

  return (
    <div className="mx-auto max-w-2xl space-y-6 pb-10">
      <div className="space-y-2">
        <Link
          href={`/events/${slug}`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {eventTitle}
        </Link>
        <h1 className="font-heading text-2xl font-bold">{ts("title")}</h1>
        <p className="text-base text-muted-foreground">{t("pageSubtitle")}</p>
        <Link
          href={`/events/${slug}/register/status`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-primary underline"
        >
          <Search className="h-5 w-5" aria-hidden="true" />
          {t("checkStatus")}
        </Link>
      </div>

      {keptList}

      {!isOnline && (
        <p role="status" className="flex items-start gap-2 rounded-xl border border-amber-400 bg-amber-50 p-4 text-base font-medium text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {ts("offlineBanner")}
        </p>
      )}

      {state === "LATE" && (
        <p className="rounded-xl border border-amber-400 bg-amber-50 p-4 text-base font-medium text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
          {ts("lateBanner")}
        </p>
      )}

      {restored && (
        <div role="status" className="space-y-2 rounded-xl border border-border bg-secondary/40 p-4 text-base">
          <p className="font-medium">{ts("restored")}</p>
          {askClear ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => startAgain(false)}
                className="min-h-12 rounded-lg bg-destructive px-4 font-semibold text-white"
              >
                {ts("clearYes")}
              </button>
              <button
                type="button"
                onClick={() => setAskClear(false)}
                className="min-h-12 rounded-lg border border-border bg-card px-4 font-semibold"
              >
                {ts("clearNo")}
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setAskClear(true)}
              className="min-h-12 rounded-lg border border-border bg-card px-4 font-semibold"
            >
              {ts("clear")}
            </button>
          )}
        </div>
      )}

      <div className="grid gap-2 sm:grid-cols-3">
        {(["NEW", "ADD_EVENTS", "CORRECTION"] as const).map((mode) => (
          <button
            key={mode}
            type="button"
            aria-pressed={requestType === mode}
            onClick={() => {
              setRequestType(mode);
              setDupWarning(false);
              setError(null);
            }}
            className={cn(
              "min-h-12 rounded-xl border px-3 py-2 text-base font-semibold",
              requestType === mode
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card hover:bg-muted",
            )}
          >
            {t(`mode.${mode}`)}
          </button>
        ))}
      </div>

      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void send(false);
        }}
        className="space-y-6"
      >
        {/* A hidden box for robots. If a phone fills it by itself, staff check the sign-up. */}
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

        <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
          <h2 className="font-heading text-lg font-bold">{t("participantSection")}</h2>

          {profile?.full_name && (
            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                aria-pressed={forSelf}
                onClick={fillFromProfile}
                className={cn(
                  "min-h-12 rounded-lg border px-3 text-base font-semibold",
                  forSelf ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
                )}
              >
                {ts("forMe", { name: profile.full_name })}
              </button>
              <button
                type="button"
                aria-pressed={!forSelf}
                onClick={() => forSelf && clearPerson(false)}
                className={cn(
                  "min-h-12 rounded-lg border px-3 text-base font-semibold",
                  !forSelf ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
                )}
              >
                {ts("forOther")}
              </button>
            </div>
          )}

          <p className="text-base text-muted-foreground">{ts("whyDetails")}</p>

          <Field label={t("fullName")} required>
            <input
              id="intake-full-name"
              name="full_name"
              type="text"
              autoComplete="off"
              value={form.fullName}
              readOnly={forSelf}
              onChange={(e) => {
                set({ fullName: e.target.value });
                setDupAck(false);
                setDupWarning(false);
              }}
              className={cn(INPUT, "read-only:bg-muted")}
            />
          </Field>

          <Field label={t("fatherName")} hint={ts("fatherHint")} required={!isCorrection}>
            <input
              id="intake-father-name"
              name="father_or_spouse_name"
              type="text"
              autoComplete="off"
              aria-invalid={bad("father_or_spouse_name")}
              value={form.fatherName}
              onChange={(e) => set({ fatherName: e.target.value })}
              className={INPUT}
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("villageUnit")} hint={t("villagePublicHint")} required={!isCorrection}>
              <input
                id="intake-village-unit"
                name="village_unit"
                type="text"
                aria-invalid={bad("village_unit")}
                value={form.villageUnit}
                onChange={(e) => set({ villageUnit: e.target.value })}
                className={INPUT}
              />
            </Field>
            <Field label={t("district")}>
              <input
                id="intake-district"
                name="district"
                type="text"
                value={form.district}
                onChange={(e) => set({ district: e.target.value })}
                className={INPUT}
              />
            </Field>
          </div>

          <Field
            label={ts("phone")}
            hint={ts("phoneHint")}
            required={!isCorrection && !(isOnBehalf && form.submittedByPhone.trim())}
          >
            <input
              id="intake-phone"
              name="phone"
              type="tel"
              inputMode="tel"
              aria-invalid={bad("phone")}
              value={form.phone}
              onChange={(e) => set({ phone: e.target.value })}
              className={INPUT}
            />
          </Field>

          {!forSelf && !isCorrection && (
            <Field label={ts("email")} hint={ts("emailHint")}>
              <input
                id="intake-email"
                name="email"
                type="email"
                inputMode="email"
                autoComplete="off"
                value={form.email}
                onChange={(e) => set({ email: e.target.value })}
                className={INPUT}
              />
            </Field>
          )}

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label={t("gender")} required={needs.includes("gender") && !isCorrection}>
              <select
                id="intake-gender"
                name="gender"
                aria-invalid={bad("gender")}
                value={form.gender}
                onChange={(e) => set({ gender: e.target.value })}
                className={INPUT}
              >
                <option value="">{t("genderSelect")}</option>
                <option value="MALE">{t("genderMale")}</option>
                <option value="FEMALE">{t("genderFemale")}</option>
                <option value="OTHER">{t("genderOther")}</option>
                <option value="PREFER_NOT_TO_SAY">{t("genderPreferNotToSay")}</option>
              </select>
            </Field>
            <Field label={t("dob")} required={needs.includes("age") && !isCorrection}>
              <input
                id="intake-dob"
                name="date_of_birth"
                type="text"
                inputMode="numeric"
                placeholder="DD-MM-YYYY"
                aria-invalid={bad("age") || !dobCheck.valid}
                value={form.dob}
                onChange={(e) => set({ dob: e.target.value })}
                className={INPUT}
              />
            </Field>
            <Field label={ts("orAge")}>
              <input
                id="intake-approx-age"
                name="approx_age"
                type="number"
                inputMode="numeric"
                min={1}
                max={120}
                value={form.approxAge}
                disabled={Boolean(dobCheck.iso)}
                onChange={(e) => set({ approxAge: e.target.value })}
                className={INPUT}
              />
            </Field>
          </div>

          {!forSelf && (
            <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-border bg-muted/30 px-4 py-2">
              <input
                id="intake-is-on-behalf"
                name="is_on_behalf"
                type="checkbox"
                checked={isOnBehalf}
                onChange={(e) => setIsOnBehalf(e.target.checked)}
                className="h-6 w-6 shrink-0"
              />
              <span className="text-base font-medium">{t("onBehalfToggle")}</span>
            </label>
          )}

          {isOnBehalf && !forSelf && (
            <div className="grid gap-4 rounded-lg border border-border bg-muted/20 p-4 sm:grid-cols-2">
              <Field label={t("submittedByName")}>
                <input
                  id="intake-submitted-by-name"
                  name="submitted_by_name"
                  type="text"
                  value={form.submittedByName}
                  onChange={(e) => set({ submittedByName: e.target.value })}
                  className={INPUT}
                />
              </Field>
              <Field label={t("submittedByPhone")}>
                <input
                  id="intake-submitted-by-phone"
                  name="submitted_by_phone"
                  type="tel"
                  inputMode="tel"
                  value={form.submittedByPhone}
                  onChange={(e) => set({ submittedByPhone: e.target.value })}
                  className={INPUT}
                />
              </Field>
            </div>
          )}
        </section>

        <section className="space-y-5 rounded-2xl border border-border bg-card p-4 sm:p-5">
          <h2 className="font-heading text-lg font-bold">{t("activitiesSection")}</h2>
          {sections.length === 0 && (
            <p className="text-base text-muted-foreground">{t("noActivities")}</p>
          )}
          {caps.totalLimit !== null && (
            <p
              aria-live="polite"
              data-testid="total-limit"
              className={cn(
                "rounded-xl border p-3 text-base",
                caps.totalFull
                  ? "border-amber-400 bg-amber-50 font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
                  : "border-border",
              )}
            >
              {ts("upToTotal", { limit: caps.totalLimit, count: caps.totalCount })}
            </p>
          )}
          {sections.map(({ key, list }) => {
            const limit =
              key === "main" ? caps.sportsLimit : key === "cultural" ? caps.culturalLimit : null;
            const count = key === "main" ? caps.sportsCount : caps.culturalCount;
            const full =
              (limit !== null && count >= limit) || (key !== "fun" && caps.totalFull);
            return (
              <div key={key} className="space-y-3" data-testid={`games-${key}`}>
                <div>
                  <h3 className="font-heading text-base font-bold">{ts(`section.${key}`)}</h3>
                  <p
                    aria-live="polite"
                    className={cn(
                      "text-base",
                      full ? "font-semibold text-amber-800 dark:text-amber-200" : "text-muted-foreground",
                    )}
                  >
                    {limit !== null
                      ? ts("upTo", { limit, count })
                      : key === "fun" || caps.totalLimit === null
                        ? ts("noLimit")
                        : null}
                  </p>
                </div>
                {list.map((mod) => (
                  <GameCard
                    key={mod.id}
                    mod={mod}
                    isCorrection={isCorrection}
                    requestType={requestType}
                    festivalClosesAt={options.festival.entries_close_at}
                    selected={selected}
                    ownName={form.fullName}
                    age={age}
                    gender={form.gender}
                    limitReached={full && mod.counts_toward_cap !== false}
                    expanded={expanded.has(mod.id)}
                    onToggleOpen={() =>
                      setExpanded((prev) => {
                        const next = new Set(prev);
                        if (!next.delete(mod.id)) next.add(mod.id);
                        return next;
                      })
                    }
                    onToggleGroup={toggleGroup}
                    onChange={(id, patch) => {
                      setError(null);
                      setSelected((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
                    }}
                    answers={answers[mod.id] ?? {}}
                    onAnswer={(name, value) => {
                      setError(null);
                      setAnswers((prev) => ({
                        ...prev,
                        [mod.id]: { ...(prev[mod.id] ?? {}), [name]: value },
                      }));
                    }}
                    rulesAccepted={Boolean(rules[mod.id])}
                    onRulesAccepted={(accepted) => {
                      setError(null);
                      setRules((prev) => ({ ...prev, [mod.id]: accepted }));
                    }}
                    formatTime={formatTime}
                  />
                ))}
              </div>
            );
          })}
        </section>

        {requestType !== "NEW" && (
          <section className="rounded-2xl border border-border bg-card p-4 sm:p-5">
            <Field label={t("correctionNote")}>
              <textarea
                id="intake-correction-note"
                name="correction_note"
                rows={3}
                maxLength={1000}
                value={form.correctionNote}
                onChange={(e) => set({ correctionNote: e.target.value })}
                placeholder={t("correctionPlaceholder")}
                className="w-full rounded-lg border border-border bg-background p-3 text-base"
              />
            </Field>
          </section>
        )}

        {!isCorrection && <FeeSummary options={options} fees={fees} />}

        {dupWarning && (
          <div className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
            <p className="flex items-start gap-2 text-base font-semibold">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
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
                  void send(true);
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
          className="inline-flex min-h-14 w-full items-center justify-center rounded-xl bg-primary px-6 text-lg font-bold text-primary-foreground disabled:opacity-60"
        >
          {busy ? t("submitting") : ts(state === "LATE" ? "sendLate" : "send")}
        </button>
        <p className="text-center text-base text-muted-foreground">{ts("needsInternet")}</p>
      </form>
    </div>
  );
}
