"use client";

import { FileText, WifiOff } from "lucide-react";
import { usePathname, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { FeeList } from "@/components/domain/events/signup/fee-list";
import { GameRow, NotFitting, type PickableGame } from "@/components/domain/events/signup/game-picker";
import {
  Fact,
  Field,
  INPUT,
  LINE_BUTTON,
  QUIET_BUTTON,
  Segments,
  STEP_TITLE,
  StepButtons,
  Steps,
  StepTitle,
  type StepName,
} from "@/components/domain/events/signup/parts";
import { EMPTY_FORM, FIELD_ID, PersonFields, type FormState } from "@/components/domain/events/signup/person-fields";
import { SignupDone } from "@/components/domain/events/signup/signup-done";
import { StartStep, WhoQuestion } from "@/components/domain/events/signup/start-step";
import { TextLink } from "@/components/domain/site/plain-list";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import { dateInWords } from "@/lib/birth-date";
import { COMMUNITY_TIME_ZONE } from "@/lib/events/dates";
import { computeAgeOn, computeCapCounts, hasPassed, intakeExtrasProblem, validateDobInput } from "@/lib/events/intake";
import {
  fetchIntakeOptions,
  fetchIntakePeople,
  submitIntake,
  type IntakeCategoryOption,
  type IntakeModuleOption,
  type IntakeOptions,
  type IntakePerson,
  type IntakeReceipt,
} from "@/lib/events/intake-api";
import { rupees } from "@/lib/events/invoice-labels";
import {
  addKeptInvoice,
  askedDetails,
  commonFee,
  draftHasAnswers,
  draftKey,
  fittingGames,
  keepKnownChoices,
  keptInvoicesKey,
  MAX_TEAM_PLAYERS,
  missingDetails,
  parseDraft,
  parseKeptInvoices,
  signupFees,
  teamPlayerNames,
  type KeptInvoice,
  type RequiredDetail,
  type SignupChoice,
  type SignupWho,
} from "@/lib/events/signup";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type RequestType = "NEW" | "ADD_EVENTS" | "CORRECTION";
type Step = Exclude<StepName, "done">;
/** What stops the step, and where on the page it is. */
interface Problem {
  text: string;
  fields?: string[];
  focus?: string;
  gameId?: string;
}

const ACCOUNT_PAGE = "/me";
const NOTICE = "rounded-xl bg-secondary px-4 py-3 font-medium";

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

/**
 * The public registration in steps (spec 038, stories 3 and 4): Participant, Events, Review, Done.
 * Visitors are first asked to sign up and can say no; members first say whom they register. Unsent
 * answers stay on the phone, also over a sign-in.
 */
export function SignupForm({ slug }: { slug: string }) {
  const search = useSearchParams();
  const pathname = usePathname();
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const locale = useLocale();
  const { isOnline } = useSync();
  const { session, isLoading: sessionLoading } = useAuth();
  const profile = session.authenticated ? session.profile : null;
  const profileId = profile?.id;

  const requestType = clampMode(search.get("mode"));
  const isCorrection = requestType === "CORRECTION";

  const [options, setOptions] = useState<IntakeOptions | null | undefined>(undefined);
  const [loadFailed, setLoadFailed] = useState(false);
  const [people, setPeople] = useState<IntakePerson[] | null | undefined>(undefined);
  const [attemptKey, setAttemptKey] = useState("");
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [storedWho, setWho] = useState<SignupWho>("");
  const [childId, setChildId] = useState("");
  const [isOnBehalf, setIsOnBehalf] = useState(false);
  const [website, setWebsite] = useState("");
  const [selected, setSelected] = useState<Record<string, SignupChoice>>({});
  const [answers, setAnswers] = useState<Record<string, Record<string, string>>>({});
  const [rules, setRules] = useState<Record<string, boolean>>({});
  const [openGames, setOpenGames] = useState<ReadonlySet<string>>(() => new Set());
  const [restored, setRestored] = useState(false);
  const [askClear, setAskClear] = useState(false);
  const [kept, setKept] = useState<KeptInvoice[]>([]);

  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [receipt, setReceipt] = useState<IntakeReceipt | null>(null);
  const sending = useRef(false);
  /** What was typed for another answer of the first question, in case the person changes it back. */
  const typed = useRef<Record<string, FormState>>({});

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
  }, [slug]);

  // Bring back what was typed before the page closed, then ask the server what is open.
  useEffect(() => {
    const draft = parseDraft(readStore(draftKey(slug)));
    setAttemptKey(draft?.key ?? generateUuidV4());
    if (draft) {
      setForm({ ...EMPTY_FORM, ...draft.form });
      setWho(draft.who);
      setChildId(draft.childId);
      setIsOnBehalf(draft.onBehalf);
      setSelected(draft.selected);
      setAnswers(draft.answers);
      setRules(draft.rules);
      setRestored(true);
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
        who: storedWho,
        childId,
        selected,
        answers,
        rules,
      };
      writeStore(draftKey(slug), draftHasAnswers(draft) ? JSON.stringify(draft) : null);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [slug, attemptKey, receipt, form, isOnBehalf, storedWho, childId, selected, answers, rules]);

  // Me and my linked children, with what their cards lack. Never stored on the phone.
  const loadPeople = useCallback(async () => {
    setPeople(undefined);
    const res = await fetchIntakePeople(slug).catch(() => null);
    setPeople(res?.ok && res.data ? res.data : null);
  }, [slug]);
  useEffect(() => {
    if (profileId) void loadPeople();
  }, [profileId, loadPeople, receipt]);

  // A guest who signs in is asked whom they register; a member who signs out starts as a visitor.
  const who: SignupWho = isCorrection
    ? "GUEST"
    : profile
      ? storedWho === "GUEST"
        ? ""
        : storedWho
      : storedWho === "GUEST"
        ? "GUEST"
        : "";
  const children = useMemo(() => (people ?? []).filter((p) => !p.is_me), [people]);
  const child = who === "OTHER" ? children.find((p) => p.member_id === childId) : undefined;
  /** Somebody whose card the site has, so that only what it lacks is asked. */
  const me = people?.find((p) => p.is_me);
  const known = who === "SELF" ? me : child;

  // A correction by a member starts with their own details, which they can type over.
  useEffect(() => {
    if (!isCorrection || !profile) return;
    setForm((prev) =>
      prev.fullName || prev.villageUnit
        ? prev
        : {
            ...prev,
            fullName: profile.full_name ?? "",
            fatherName: profile.father_or_spouse_name ?? "",
            villageUnit: profile.village_unit ?? "",
            phone: profile.phone ?? "",
          },
    );
  }, [isCorrection, profile]);

  const dobCheck = useMemo(() => validateDobInput(form.dob), [form.dob]);
  const typedAge = useMemo(() => {
    if (dobCheck.valid && dobCheck.iso) return computeAgeOn(dobCheck.iso, options?.age_on);
    const n = Number(form.approxAge.trim());
    return Number.isInteger(n) && n >= 1 && n <= 120 ? n : null;
  }, [dobCheck, form.approxAge, options?.age_on]);
  const age = known?.age ?? typedAge;
  const gender = known?.gender || form.gender;
  const name = known?.full_name ? pickField(locale, known, "full_name") : form.fullName.trim();
  const entered = useMemo(() => new Set(known?.entered_category_ids ?? []), [known]);

  // Only the groups being played: closed ones are for corrections alone (spec 032, FR-015).
  const modules = useMemo(() => {
    const all = options?.modules ?? [];
    if (isCorrection) return all;
    return all
      .map((m) => ({ ...m, categories: m.categories.filter((c) => c.registration_open || entered.has(c.id)) }))
      .filter((m) => m.categories.length > 0);
  }, [options, isCorrection, entered]);
  const allGroups = useMemo(() => modules.flatMap((m) => m.categories), [modules]);
  const asked = useMemo(() => (known ? askedDetails(known.missing, allGroups) : null), [known, allGroups]);
  const { games, others } = useMemo<{ games: PickableGame[]; others: React.ComponentProps<typeof NotFitting>["others"] }>(
    () =>
      isCorrection
        ? { games: modules.filter((m) => m.categories.length > 0).map((mod) => ({ mod, groups: [...mod.categories] })), others: [] }
        : fittingGames<IntakeCategoryOption, IntakeModuleOption>(modules, { age, gender }, entered),
    [isCorrection, modules, age, gender, entered],
  );
  /** Choices that do not fit after the person was changed do not count and are not sent. */
  const chosen = useMemo(
    () => keepKnownChoices(selected, new Set(games.flatMap((g) => g.groups.map((c) => c.id)))),
    [selected, games],
  );
  const chosenGroups = useMemo(() => allGroups.filter((c) => c.id in chosen), [allGroups, chosen]);
  const moduleOfGroup = useMemo(
    () => new Map(modules.flatMap((m) => m.categories.map((c) => [c.id, m] as const))),
    [modules],
  );

  const caps = useMemo(
    () =>
      computeCapCounts(
        modules.filter((m) => m.counts_toward_cap !== false && m.kind !== "FUN"),
        [...Object.keys(chosen), ...entered],
        options?.festival,
      ),
    [modules, options?.festival, chosen, entered],
  );
  const alreadyIn = useMemo(
    () => new Set(modules.filter((m) => m.categories.some((c) => entered.has(c.id))).map((m) => m.id)),
    [modules, entered],
  );
  const fees = useMemo(
    () =>
      signupFees(
        // One more group of a game that is on the invoice already costs nothing more.
        modules.map((m) =>
          alreadyIn.has(m.id) && m.effective_fee_billing_basis !== "PER_ENTRY" ? { ...m, entry_fee_amount: 0 } : m,
        ),
        chosen,
        name,
        Boolean(known?.no_fee),
      ),
    [modules, alreadyIn, chosen, name, known],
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

  const missingText = (fields: readonly string[]) =>
    t("missing", { list: fields.map((f) => t(`detail.${f}`)).join(", ") });

  /** What is wrong with the first step, or null. */
  const personProblem = (): Problem | null => {
    if (!who) return { text: t("whoFirst") };
    if (who === "SELF" && !known) return { text: t("peopleFailed") };
    if (!name) return { text: ti("error.nameRequired"), fields: ["full_name"], focus: "intake-full-name" };
    if (!dobCheck.valid) {
      return { text: ti(`error.${dobCheck.error ?? "invalid_date"}`), fields: ["age"], focus: FIELD_ID.age };
    }
    if (form.approxAge.trim() && !dobCheck.iso && typedAge === null) {
      return { text: ti("error.invalidAge"), fields: ["age"], focus: "intake-approx-age" };
    }
    if (isCorrection) return null;
    const lacks = (field: string) => known !== undefined && known.missing.includes(field);
    const missing = missingDetails(
      {
        fatherName: known && !lacks("father_or_spouse_name") ? "x" : form.fatherName,
        villageUnit: known && !lacks("village_unit") ? "x" : form.villageUnit,
        phone: known && !lacks("phone") ? "x" : form.phone,
        submittedByPhone: who === "OTHER" ? (profile?.phone ?? "") : isOnBehalf ? form.submittedByPhone : "",
        age,
        // "Other" is an answer. Which groups it opens is decided in the next step.
        gender: gender ? "MALE" : "",
      },
      allGroups,
    );
    // Of a new person always: the right groups and the same person found again depend on them.
    if (!known && age === null && !missing.includes("age")) missing.push("age");
    if (!known && !gender && !missing.includes("gender")) missing.push("gender");
    return missing.length > 0
      ? { text: missingText(missing), fields: missing, focus: FIELD_ID[missing[0] as RequiredDetail] }
      : null;
  };

  const capProblem = (): Problem | null => {
    const say = (key: string, limit: number, count: number) => ({ text: ti(key, { limit, selected: count }) });
    if (caps.sportsExceeded && caps.sportsLimit !== null) {
      return say("error.entryLimitSports", caps.sportsLimit, caps.sportsCount);
    }
    if (caps.culturalExceeded && caps.culturalLimit !== null) {
      return say("error.entryLimitCultural", caps.culturalLimit, caps.culturalCount);
    }
    if (caps.totalExceeded && caps.totalLimit !== null) {
      return say("error.entryLimitTotal", caps.totalLimit, caps.totalCount);
    }
    return null;
  };

  /** What is wrong with the chosen events, or null. */
  const eventsProblem = (): Problem | null => {
    const unclear = games.find((g) => openGames.has(g.mod.id) && !g.groups.some((c) => c.id in chosen));
    if (unclear) {
      return {
        text: t("chooseHow", { game: pickField(locale, unclear.mod, "name") }),
        gameId: unclear.mod.id,
        focus: `game-${unclear.mod.id}`,
      };
    }
    if (isCorrection) {
      return form.correctionNote.trim() || chosenGroups.length > 0
        ? null
        : { text: t("correctionEmpty"), focus: "intake-correction-note" };
    }
    if (chosenGroups.length === 0) return { text: ti("error.pickActivity") };
    const overLimit = capProblem();
    if (overLimit) return overLimit;
    for (const cat of chosenGroups) {
      const choice = chosen[cat.id];
      if (!choice) continue;
      if (choice.partner_mode === "NAMED" && !choice.partner_name.trim()) {
        return { text: ti("error.partnerNameRequired"), focus: `intake-partner-name-${cat.id}` };
      }
      if (choice.team_mode === "HAVE_TEAM") {
        const count = teamPlayerNames(choice.team_players, name).length;
        if (!choice.team_name.trim()) {
          return { text: ti("error.team_name_required"), focus: `intake-team-name-${cat.id}` };
        }
        if (count === 0 || count > MAX_TEAM_PLAYERS) {
          const code = count === 0 ? "team_players_required" : "team_too_big";
          return { text: ti(`error.${code}`, { limit: MAX_TEAM_PLAYERS }), focus: `intake-team-players-${cat.id}` };
        }
      }
    }
    for (const { mod, groups } of games) {
      if (!groups.some((c) => c.id in chosen)) continue;
      const wrong = intakeExtrasProblem(mod.intake_prompts ?? [], answers[mod.id] ?? {}, {
        required: Boolean(mod.rules_declaration_required),
        accepted: Boolean(rules[mod.id]),
      });
      if (wrong) {
        return { text: `${pickField(locale, mod, "name")}: ${ti(wrong)}`, gameId: mod.id, focus: `game-${mod.id}` };
      }
    }
    return null;
  };

  // The step is in the address, so that the phone's own "back" goes one step back, not away.
  const wanted = search.get("step");
  const ready = Boolean(options) && Boolean(attemptKey) && !sessionLoading && (!profileId || people !== undefined);
  const step: Step =
    !ready || wanted === null || wanted === "person" || personProblem()
      ? "person"
      : wanted === "review" && !eventsProblem()
        ? "review"
        : "events";
  const addressOf = (next: Step) => {
    const query = new URLSearchParams(search.toString());
    if (next === "person") query.delete("step");
    else query.set("step", next);
    return query.size > 0 ? `${pathname}?${query.toString()}` : pathname;
  };
  const go = (next: Step) => {
    setProblem(null);
    window.history.pushState(null, "", addressOf(next));
    window.scrollTo({ top: 0 });
  };
  const wrongAddress = ready && !receipt && wanted !== null && wanted !== step ? addressOf(step) : null;
  useEffect(() => {
    if (wrongAddress) window.history.replaceState(null, "", wrongAddress);
  }, [wrongAddress]);

  const stop = (found: Problem) => {
    setProblem(found);
    const target = found.focus ? document.getElementById(found.focus) : null;
    target?.focus();
    target?.scrollIntoView({ block: "center" });
  };
  const set = (patch: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...patch }));
    setProblem(null);
  };

  /** Another answer to the first question: the details of one person never go to another. */
  const choosePerson = (nextWho: SignupWho, nextChild: string) => {
    const keyOf = (w: SignupWho, c: string) => (w === "OTHER" ? `OTHER:${c}` : w);
    const from = keyOf(storedWho, childId);
    const to = keyOf(nextWho, nextChild);
    setProblem(null);
    if (from !== to) {
      typed.current[from] = form;
      // What a visitor typed before signing in is kept for the "someone else" they go on with.
      const wasVisitor = storedWho === "" || storedWho === "GUEST";
      if (typed.current[to]) setForm(typed.current[to]);
      else if (!wasVisitor || nextWho === "SELF" || nextChild) setForm(EMPTY_FORM);
      setWho(nextWho);
      setChildId(nextChild);
    }
    const person =
      nextWho === "SELF" ? people?.find((p) => p.is_me) : children.find((p) => p.member_id === nextChild);
    // Nothing to ask: straight to the events (SC-006).
    if (person && askedDetails(person.missing, allGroups).length === 0) go("events");
  };

  const startAgain = (keepHome: boolean) => {
    writeStore(draftKey(slug), null);
    typed.current = {};
    setAttemptKey(generateUuidV4());
    setForm((prev) => ({
      ...EMPTY_FORM,
      ...(keepHome
        ? {
            villageUnit: prev.villageUnit,
            submittedByName: prev.submittedByName,
            submittedByPhone: prev.submittedByPhone,
          }
        : {}),
    }));
    // Visitors who said "no thanks" are not asked again; members say each time whom they register.
    setWho(storedWho === "GUEST" && !profile ? "GUEST" : "");
    setChildId("");
    if (!keepHome) setIsOnBehalf(false);
    setSelected({});
    setAnswers({});
    setRules({});
    setOpenGames(new Set());
    setReceipt(null);
    setRestored(false);
    setAskClear(false);
    go("person");
  };

  const explain = (code: string, body: Record<string, unknown> | null | undefined): Problem => {
    if (code === "details_required") {
      const fields = (Array.isArray(body?.fields) ? body.fields : []).filter(
        (f): f is RequiredDetail => typeof f === "string" && f in FIELD_ID,
      );
      return { text: missingText(fields), fields };
    }
    if (code === "activity_registration_closed") return { text: ti("activityClosedError") };
    if (code === "intake_prompt_required") return { text: ti("promptRequiredError") };
    if (code === "invalid_intake_prompt_value") return { text: ti("promptInvalidValueError") };
    if (code === "rules_declaration_required") return { text: ti("rulesDeclarationRequiredError") };
    if (code === "entry_limit_exceeded") {
      const limit = Number(body?.limit ?? 0);
      const values = { limit, selected: Number(body?.selected ?? 0) };
      const bucket = String(body?.bucket ?? "").toLowerCase();
      if (limit > 0 && bucket === "sports") return { text: ti("error.entryLimitSports", values) };
      if (limit > 0 && bucket === "cultural") return { text: ti("error.entryLimitCultural", values) };
      if (limit > 0 && bucket === "total") return { text: ti("error.entryLimitTotal", values) };
    }
    if (code === "team_too_big") {
      return { text: ti("error.team_too_big", { limit: Number(body?.limit ?? MAX_TEAM_PLAYERS) }) };
    }
    return { text: ti.has(`error.${code}`) ? ti(`error.${code}`) : ti("error.failed") };
  };

  const send = async () => {
    if (sending.current) return;
    setProblem(null);
    const found = personProblem() ?? eventsProblem();
    if (found) return stop(found);
    if (!isOnline) return stop({ text: t("offlineSend") });

    const forOther = who === "OTHER" && !child;
    sending.current = true;
    setBusy(true);
    try {
      const res = await submitIntake(slug, {
        idempotency_key: attemptKey,
        website,
        request_type: known ? "NEW" : requestType,
        full_name: known?.full_name || form.fullName.trim(),
        father_or_spouse_name: form.fatherName.trim(),
        gender: form.gender,
        date_of_birth: dobCheck.iso,
        approx_age: dobCheck.iso ? null : typedAge,
        village_unit: form.villageUnit.trim(),
        district: form.district.trim(),
        phone: form.phone.trim(),
        email: known ? "" : form.email.trim(),
        for_self: who === "SELF",
        for_member_id: child?.member_id ?? null,
        is_on_behalf: forOther || (who === "GUEST" && isOnBehalf),
        submitted_by_name: forOther ? (profile?.full_name ?? "") : isOnBehalf ? form.submittedByName.trim() : "",
        submitted_by_phone: forOther ? (profile?.phone ?? "") : isOnBehalf ? form.submittedByPhone.trim() : "",
        correction_note: form.correctionNote.trim(),
        items: chosenGroups.flatMap((cat) => {
          const choice = chosen[cat.id];
          if (!choice) return [];
          const modId = moduleOfGroup.get(cat.id)?.id ?? "";
          const hasTeam = choice.team_mode === "HAVE_TEAM";
          return [
            {
              category_id: cat.id,
              partner_mode: choice.partner_mode,
              partner_name: choice.partner_name.trim(),
              partner_phone: choice.partner_phone.trim(),
              performance_title: choice.performance_title.trim(),
              team_mode: choice.team_mode,
              team_name: hasTeam ? choice.team_name.trim() : "",
              team_players: hasTeam ? teamPlayerNames(choice.team_players, name) : [],
              ...(answers[modId] ? { custom_responses: answers[modId] } : {}),
              ...(rules[modId] ? { rules_declaration_accepted: true } : {}),
            },
          ];
        }),
      });
      if (!res.ok || !res.data) {
        if (res.status === 429) return stop({ text: ti("error.rateLimited") });
        return stop(explain(String(res.errorBody?.code ?? "failed"), res.errorBody));
      }
      // Only now is it saved: the answers may leave the phone, and the next one gets a new key.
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
      // The reply was lost, but it may be saved. The same key makes sending again safe.
      stop({ text: t("lostReply") });
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };

  if (options === null) {
    return (
      <div className="max-w-xl space-y-4">
        <p className="text-[17px]">{loadFailed ? t("loadFailed") : ti("eventNotFound")}</p>
        {loadFailed ? (
          <button type="button" onClick={() => void loadOptions()} className={LINE_BUTTON}>
            {t("tryAgain")}
          </button>
        ) : (
          <TextLink href="/events">{ti("backToEvents")}</TextLink>
        )}
      </div>
    );
  }
  if (!options || !ready) {
    return <div aria-busy="true" className="h-96 max-w-xl animate-pulse rounded-xl bg-secondary" />;
  }

  if (receipt) {
    return (
      <SignupDone
        slug={slug}
        receipt={receipt}
        who={who}
        child={child ? { memberId: child.member_id } : null}
        onAnother={() => startAgain(true)}
      />
    );
  }

  const state = options.festival.intake_state;
  const quietLinks = (
    <div className="flex flex-col items-start border-t border-border pt-1.5">
      <TextLink href={`/events/${slug}/digitize/status`}>{t("checkMine")}</TextLink>
      {state !== "CLOSED" && state !== "NOT_YET" && (
        <TextLink href={`/events/${slug}/digitize?mode=correction`}>{t("changeMine")}</TextLink>
      )}
    </div>
  );
  const keptList = kept.length > 0 && (
    <section>
      <h2 className="font-heading text-[19px] font-bold">{t("keptHeading")}</h2>
      <ul className="divide-y divide-border">
        {kept.map((item) => (
          <li key={item.number}>
            <Link
              href={`/events/${slug}/digitize/status?code=${encodeURIComponent(item.number)}`}
              className="flex min-h-14 items-center gap-3 py-2 hover:text-primary"
            >
              <FileText className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span className="min-w-0 break-words">
                <span className="block text-[17px] font-semibold">{item.name}</span>
                <span className="block text-muted-foreground">{item.number}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={() => {
          writeStore(keptInvoicesKey(slug), null);
          setKept([]);
        }}
        className={QUIET_BUTTON}
      >
        {t("keptRemove")}
      </button>
    </section>
  );

  if (state === "CLOSED" || state === "NOT_YET") {
    const opensAt = options.festival.entries_open_at;
    const closesAt = options.festival.entries_close_at;
    return (
      <div className="max-w-xl space-y-5">
        <h1 className={STEP_TITLE}>{t("startTitle")}</h1>
        <div className="space-y-1 rounded-xl bg-secondary p-5 text-[17px]">
          <p className="font-semibold">
            {state === "NOT_YET" && opensAt ? t("notYet", { time: formatTime(opensAt) }) : ti("closedMessage")}
          </p>
          {state === "CLOSED" && closesAt && hasPassed(closesAt) && (
            <p>{ti("closedOnLabel", { time: formatTime(closesAt) })}</p>
          )}
        </div>
        {quietLinks}
        {keptList}
      </div>
    );
  }

  const notices = (
    <>
      {!isOnline && (
        <p role="status" className={cn(NOTICE, "flex items-start gap-3")}>
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offlineBanner")}
        </p>
      )}
      {state === "LATE" && <p className={NOTICE}>{t("lateBanner")}</p>}
    </>
  );

  if (!who && !profile) {
    return (
      <StartStep slug={slug} onGuest={() => choosePerson("GUEST", "")}>
        {notices}
        {quietLinks}
        {keptList}
      </StartStep>
    );
  }

  const robotBox = (
    /* A hidden box for robots. If a phone fills it by itself, staff check the registration. */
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
  );
  const bad = (field: string) => Boolean(problem?.fields?.includes(field));

  if (step === "person") {
    const next = () => {
      const found = personProblem();
      if (found) stop(found);
      else go("events");
    };
    const newPerson = who === "OTHER" && !child;
    return (
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          next();
        }}
        className="flex max-w-xl flex-col gap-6"
      >
        {robotBox}
        <Steps at="person" />
        {notices}
        {restored && (
          <div role="status" className={cn(NOTICE, "space-y-1")}>
            <p>{t("restored")}</p>
            {askClear ? (
              <div className="grid grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => startAgain(false)}
                  className="min-h-12 rounded-[10px] bg-destructive px-3 font-semibold text-white"
                >
                  {t("clearYes")}
                </button>
                <button
                  type="button"
                  onClick={() => setAskClear(false)}
                  className="min-h-12 rounded-[10px] border border-input bg-background px-3 font-semibold"
                >
                  {t("clearNo")}
                </button>
              </div>
            ) : (
              <button type="button" onClick={() => setAskClear(true)} className={QUIET_BUTTON}>
                {t("clear")}
              </button>
            )}
          </div>
        )}

        {profile && !isCorrection ? (
          <WhoQuestion
            me={[pickField(locale, me ?? profile, "full_name"), pickField(locale, me ?? profile, "village_unit")]
              .filter(Boolean)
              .join(", ")}
            isSelf={who === "SELF"}
            isOther={who === "OTHER"}
            onSelf={() => choosePerson("SELF", "")}
            onOther={() => choosePerson("OTHER", "")}
          />
        ) : (
          <div className="space-y-1">
            <StepTitle>{t(isCorrection ? "changeMine" : "whoTakesPart")}</StepTitle>
            {isCorrection && <p className="text-muted-foreground">{t("changeHint")}</p>}
          </div>
        )}

        {who === "SELF" && people === null && (
          <div className={cn(NOTICE, "space-y-2")}>
            <p>{t("peopleFailed")}</p>
            <button type="button" onClick={() => void loadPeople()} className={QUIET_BUTTON}>
              {t("tryAgain")}
            </button>
          </div>
        )}
        {who === "OTHER" && children.length > 0 && (
          <Segments
            label={t("whoIsIt")}
            columns="grid-cols-2"
            options={[
              ...children.map((c) => ({
                value: c.member_id,
                label: t("myChild", { name: pickField(locale, c, "full_name") }),
              })),
              { value: "", label: t("newPerson") },
            ]}
            isOn={(v) => v === (child?.member_id ?? "")}
            onPick={(v) => choosePerson("OTHER", v)}
          />
        )}
        {known && (
          <section>
            <p className="pb-1 font-semibold text-success dark:text-emerald-400">
              {t(who === "SELF" ? "savedToMe" : "savedToChild")}
            </p>
            <dl>
              {known.full_name && <Fact label={t("fullName")}>{pickField(locale, known, "full_name")}</Fact>}
              {known.village_unit && <Fact label={t("village")}>{pickField(locale, known, "village_unit")}</Fact>}
              {who === "SELF" && profile?.date_of_birth && (
                <Fact label={ti("dob")}>{dateInWords(profile.date_of_birth, locale)}</Fact>
              )}
              {who === "SELF" && profile?.phone && <Fact label={t("phone")}>{profile.phone.replace(/^\+91(\d{5})(\d{5})$/, "$1 $2")}</Fact>}
            </dl>
            {who === "SELF" && <TextLink href={ACCOUNT_PAGE}>{t("changeDetails")}</TextLink>}
            {asked && asked.length > 0 && <p className="pt-3 text-[17px] font-semibold">{t("onlyMissing")}</p>}
          </section>
        )}
        {(known || newPerson || who === "GUEST") && (
          <PersonFields
            form={form}
            set={set}
            bad={bad}
            asked={asked}
            phoneHint={t(newPerson && profile?.phone ? "phoneOther" : "phoneWhy")}
            phoneOptional={
              (newPerson && Boolean(profile?.phone)) || (who === "GUEST" && isOnBehalf && Boolean(form.submittedByPhone.trim()))
            }
            withMore={!known}
            allOptional={isCorrection}
          />
        )}
        {who === "GUEST" && (
          <div className="space-y-4">
            <label className="flex min-h-13 cursor-pointer items-center gap-3 font-medium">
              <input
                id="intake-is-on-behalf"
                name="is_on_behalf"
                type="checkbox"
                checked={isOnBehalf}
                onChange={(e) => {
                  setIsOnBehalf(e.target.checked);
                  setProblem(null);
                }}
                className="h-6 w-6 shrink-0 accent-primary"
              />
              {t("fillingForOther")}
            </label>
            {isOnBehalf && (
              <div className="space-y-4 border-l-4 border-accent pl-4">
                <Field label={ti("submittedByName")} optional>
                  <input
                    id="intake-submitted-by-name"
                    name="submitted_by_name"
                    type="text"
                    value={form.submittedByName}
                    onChange={(e) => set({ submittedByName: e.target.value })}
                    className={INPUT}
                  />
                </Field>
                <Field label={ti("submittedByPhone")} hint={t("submittedPhoneHint")}>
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
          </div>
        )}

        {who ? (
          <StepButtons
            next={t("nextEvents")}
            onNext={next}
            onBack={
              isCorrection
                ? undefined
                : () => {
                    // Back to the first question; what was typed stays.
                    typed.current[who === "OTHER" ? `OTHER:${childId}` : who] = form;
                    if (who !== "GUEST") setForm(EMPTY_FORM);
                    setProblem(null);
                    setWho("");
                    window.scrollTo({ top: 0 });
                  }
            }
            problem={problem?.text ?? null}
          />
        ) : (
          <>
            {quietLinks}
            {keptList}
          </>
        )}
      </form>
    );
  }

  const gamesOf = (key: "main" | "fun" | "cultural"): PickableGame[] =>
    games.filter(({ mod }) => (mod.kind === "FUN" ? "fun" : mod.is_cultural ? "cultural" : "main") === key);
  const saidFee = commonFee(modules);
  const enteredNames = modules
    .filter((m) => alreadyIn.has(m.id))
    .map((m) => pickField(locale, m, "name"))
    .join(", ");
  const limitWords = [
    caps.sportsLimit !== null && (caps.totalLimit === null || caps.sportsLimit < caps.totalLimit)
      ? t("mostSports", { limit: caps.sportsLimit })
      : "",
    caps.culturalLimit !== null && (caps.totalLimit === null || caps.culturalLimit < caps.totalLimit)
      ? t("mostCultural", { limit: caps.culturalLimit })
      : "",
    saidFee !== null ? t("feeEach", { amount: rupees(saidFee) }) : "",
  ].filter(Boolean);

  const section = (key: "main" | "fun" | "cultural") => {
    const list = gamesOf(key);
    if (list.length === 0) return null;
    const bucketFull = key === "main" ? caps.sportsFull : key === "cultural" ? caps.culturalFull : false;
    return (
      <section key={key} data-testid={`games-${key}`}>
        <h2 className="font-heading text-[19px] font-bold">{t(`section.${key}`)}</h2>
        <ul className="divide-y divide-border">
          {list.map((game) => {
            const { mod } = game;
            const counts = key !== "fun" && mod.counts_toward_cap !== false;
            const last = mod.entries_close_at;
            return (
              <GameRow
                key={mod.id}
                game={game}
                selected={chosen}
                isOpen={openGames.has(mod.id)}
                onOpen={(open) => {
                  setProblem(null);
                  setOpenGames((prev) => {
                    const nextSet = new Set(prev);
                    if (open) nextSet.add(mod.id);
                    else nextSet.delete(mod.id);
                    return nextSet;
                  });
                }}
                onSelected={(change) => {
                  setProblem(null);
                  setSelected((prev) => change(prev));
                }}
                full={!isCorrection && counts && !alreadyIn.has(mod.id) && (bucketFull || caps.totalFull)}
                saidFee={saidFee}
                extraClosing={
                  last && last !== options.festival.entries_close_at && !hasPassed(last) && !isCorrection
                    ? ti("closesAtLabel", { time: formatTime(last) })
                    : ""
                }
                ownName={name}
                answers={answers[mod.id] ?? {}}
                onAnswer={(key2, value) => {
                  setProblem(null);
                  setAnswers((prev) => ({ ...prev, [mod.id]: { ...(prev[mod.id] ?? {}), [key2]: value } }));
                }}
                rulesAccepted={Boolean(rules[mod.id])}
                onRulesAccepted={(accepted) => {
                  setProblem(null);
                  setRules((prev) => ({ ...prev, [mod.id]: accepted }));
                }}
                invalid={problem?.gameId === mod.id}
              />
            );
          })}
        </ul>
      </section>
    );
  };

  const feeList = <FeeList modules={modules} selected={chosen} fees={fees} alreadyIn={alreadyIn} />;

  if (step === "events") {
    const next = () => {
      const found = eventsProblem();
      if (found) stop(found);
      else go("review");
    };
    return (
      <div className="space-y-6">
        <Steps at="events" />
        <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-14">
          <div className="min-w-0 space-y-6">
            <div className="space-y-1.5">
              <StepTitle>{t(isCorrection ? "whichEvents" : "chooseEvents")}</StepTitle>
              <p className="flex flex-wrap items-center gap-x-3 text-muted-foreground">
                <span className="break-words">
                  {name}
                  {!isCorrection && `. ${t("onlyFitting")}`}
                </span>
                {known && (
                  <button type="button" onClick={() => go("person")} className={QUIET_BUTTON}>
                    {t("change")}
                  </button>
                )}
              </p>
            </div>
            {isCorrection || requestType === "ADD_EVENTS" ? (
              <Field label={ti("correctionNote")} optional={!isCorrection}>
                <textarea
                  id="intake-correction-note"
                  name="correction_note"
                  rows={3}
                  maxLength={1000}
                  value={form.correctionNote}
                  onChange={(e) => set({ correctionNote: e.target.value })}
                  placeholder={ti("correctionPlaceholder")}
                  className={cn(INPUT, "py-3")}
                />
              </Field>
            ) : null}
            {!isCorrection && (
              <p aria-live="polite" data-testid="total-limit" className="rounded-[10px] bg-accent px-3.5 py-3">
                <strong>
                  {caps.totalLimit !== null
                    ? t("chosenOf", { count: caps.totalCount, limit: caps.totalLimit })
                    : t("chosenCount", { count: caps.totalCount })}
                </strong>{" "}
                {limitWords.join(" ")}
              </p>
            )}
            {enteredNames && <p className="font-medium">{t("alreadyRegistered", { games: enteredNames })}</p>}
            {games.length === 0 && <p className="rounded-xl bg-secondary p-5">{t("nothingFits")}</p>}
            <div className="space-y-6 lg:grid lg:grid-cols-2 lg:gap-x-10 lg:space-y-0">
              <div className="space-y-6">
                {section("main")}
                {section("fun")}
              </div>
              {section("cultural")}
            </div>
            <NotFitting others={others} />
          </div>
          <aside className="mt-6 lg:sticky lg:top-24 lg:mt-0 lg:self-start lg:rounded-[14px] lg:bg-secondary lg:p-5">
            <div className="hidden lg:block">
              <h2 className="font-heading text-xl font-bold">{t("yourRegistration")}</h2>
              <p className="break-words">{name}</p>
              {fees.lines.length > 0 && feeList}
            </div>
            <StepButtons
              next={t("nextReview")}
              onNext={next}
              onBack={() => go("person")}
              problem={problem?.text ?? null}
              className="lg:bg-transparent lg:pb-0"
            />
          </aside>
        </div>
      </div>
    );
  }

  const typedDate = dobCheck.iso ? dateInWords(dobCheck.iso, locale) : "";
  const about = [
    (known && pickField(locale, known, "village_unit")) || form.villageUnit.trim(),
    (who === "SELF" && profile?.date_of_birth ? dateInWords(profile.date_of_birth, locale) : typedDate) ||
      (age !== null ? t("ageYears", { age }) : ""),
    known ? "" : form.phone.trim() || (who === "OTHER" ? (profile?.phone ?? "") : form.submittedByPhone.trim()),
  ].filter(Boolean);
  const changeRow = (title: string, to: Step) => (
    <div className="flex items-center justify-between gap-3">
      <h2 className="font-heading text-[19px] font-bold">{title}</h2>
      <button type="button" onClick={() => go(to)} aria-label={`${t("change")}: ${title}`} className={QUIET_BUTTON}>
        {t("change")}
      </button>
    </div>
  );

  return (
    <div className="flex max-w-xl flex-col gap-6">
      {robotBox}
      <Steps at="review" />
      {notices}
      <StepTitle>{t("reviewTitle")}</StepTitle>
      <section>
        {changeRow(t("step.person"), "person")}
        <p className="text-[17px] leading-7">
          <strong className="break-words">{name}</strong>
          {about.map((line) => (
            <span key={line} className="block break-words">
              {line}
            </span>
          ))}
        </p>
      </section>
      <section>
        {changeRow(t("step.events"), "events")}
        {isCorrection ? (
          <p className="break-words">
            {chosenGroups
              .map((c) => `${pickField(locale, moduleOfGroup.get(c.id), "name")}, ${pickField(locale, c, "name")}`)
              .join("; ") || t("noEventChosen")}
          </p>
        ) : (
          feeList
        )}
      </section>
      {form.correctionNote.trim() && requestType !== "NEW" && (
        <section>
          <h2 className="font-heading text-[19px] font-bold">{ti("correctionNote")}</h2>
          <p className="whitespace-pre-line break-words">{form.correctionNote.trim()}</p>
        </section>
      )}
      {!isCorrection && (
        <div className="space-y-2 text-muted-foreground">
          <p>{t("whoSetsFee")}</p>
          {fees.total > 0 && options.festival.fee_instructions && (
            <p className="whitespace-pre-line break-words">{pickField(locale, options.festival, "fee_instructions")}</p>
          )}
        </div>
      )}
      <StepButtons
        next={busy ? ti("submitting") : t(isCorrection ? "sendChange" : state === "LATE" ? "sendLate" : "submit")}
        onNext={() => void send()}
        onBack={() => go("events")}
        busy={busy}
        problem={problem?.text ?? null}
      />
    </div>
  );
}
