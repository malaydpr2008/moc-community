"use client";

import * as React from "react";
import { AlertTriangle, ArrowLeft, ArrowRight, CheckCircle2, Download, FileSpreadsheet, Upload } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { apiFetch, type FestivalList, type MemberImportResult } from "@moc-community/api-client";

import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { deskHref } from "@/lib/event-desk";
import { fetchFestivals } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Row = MemberImportResult["rows"][number];
type Problem = Row["problems"][number];
type Entry = Row["entries"][number];

function Step({ n, title, active, children }: { n: number; title: string; active: boolean; children?: React.ReactNode }) {
  return (
    <section className={cn("rounded-xl border bg-card p-5", active ? "border-primary" : "border-border opacity-70")}>
      <h2 className="mb-3 flex items-center gap-3 text-lg font-bold">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-sm text-primary-foreground">{n}</span>
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Spec 010 US2: download the sample, upload, check the preview, import. */
function ImportMembersContent() {
  const t = useTranslations("register.import");
  const tf = useTranslations("register.form");
  const tReq = useTranslations("requests");
  const tRegExcel = useTranslations("registrationExcel");
  const tFile = useTranslations("desk.files.error");
  const searchParams = useSearchParams();
  const initialEvent = (searchParams.get("event") ?? "").trim();
  const [file, setFile] = React.useState<File | null>(null);
  const [onMatch, setOnMatch] = React.useState<"update" | "skip">("update");
  const [result, setResult] = React.useState<MemberImportResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const locale = useLocale();
  const [events, setEvents] = React.useState<FestivalList[]>([]);
  const [eventSlug, setEventSlug] = React.useState(initialEvent);

  React.useEffect(() => {
    void fetchFestivals(true).then((res) => {
      if (!res.ok || !res.data) return;
      const list = res.data.filter((f) => !f.is_casual_bucket && !f.is_practice && f.status !== "ARCHIVED");
      setEvents(list);
      setEventSlug((old) => old || initialEvent || list.find((f) => f.is_current)?.slug || "");
    });
  }, [initialEvent]);

  async function send(chosen: File, mode: "preview" | "import", match = onMatch, event = eventSlug) {
    setBusy(true);
    setError(null);
    const body = new FormData();
    body.set("file", chosen);
    body.set("mode", mode);
    body.set("on_match", match);
    if (event) body.set("festival", event);
    const res = await apiFetch<MemberImportResult & { code?: string }>("/api/v1/admin/members/import/", { method: "POST", body });
    setBusy(false);
    if (!res.ok || !res.data) {
      const code = (res.error ?? "").trim();
      const known = t.has(`fileProblem.${code}`) ? t(`fileProblem.${code}`) : null;
      setError(known ?? (tFile.has(code) ? tFile(code, { limit: 0 }) : t("fileProblem.unreadable")));
      setResult(null);
      return;
    }
    setResult(res.data);
  }

  // "14", or "14 (Men)" when it stands on another sheet.
  const rowOf = (p: { row?: number; sheet?: string }) => (p.sheet ? `${p.row ?? 0} (${p.sheet})` : String(p.row ?? 0));
  const problemText = (p: Problem) => {
    if (p.code === "same_phone" || p.code === "same_email") return t(`problem.${p.code}`, { row: rowOf(p) });
    return t(`problem.${p.code}`, { value: p.value ?? "" });
  };

  const fieldName = (name: string) => {
    const map: Record<string, string> = {
      full_name: tf("name"),
      father_or_spouse_name: tf("fatherName"),
      phone: tf("phone"),
      email: tf("email"),
      gender: tf("gender"),
      date_of_birth: tf("dateOfBirth"),
      approx_age: tf("approxAge"),
      village_unit: tf("villageUnit"),
      district: tf("district"),
      address: tf("address"),
      work_occupation: tf("occupation"),
      full_name_hi: t("field.full_name_hi"),
      village_unit_hi: t("field.village_unit_hi"),
    };
    return map[name] ?? name;
  };

  const saved = result?.saved;
  const counts = result?.counts;
  const willSave = counts ? counts.new + counts.update : 0;
  const willDo = willSave + (counts?.entries_new ?? 0);
  const problems = result?.rows.filter((r) => r.status === "problem") ?? [];
  const updates = result?.rows.filter((r) => r.status === "update") ?? [];
  const existing = counts ? counts.update + counts.same + counts.skip : 0;
  const hasEntries = result?.columns.matched.includes("entries") ?? false;
  const entryIssues =
    result?.rows
      .filter((r) => r.status !== "problem")
      .map((r) => ({
        row: r,
        bad: r.entries.filter(
          (e) => e.status !== "new" && e.status !== "already" && e.status !== "looking_for_partner",
        ),
      }))
      .filter((x) => x.bad.length > 0) ?? [];
  const lookingRows =
    result?.rows
      .filter((r) => r.status !== "problem")
      .map((r) => ({
        row: r,
        items: r.entries.filter((e) => e.status === "looking_for_partner"),
      }))
      .filter((x) => x.items.length > 0) ?? [];
  const warningRows =
    result?.rows.filter((r) => r.status !== "problem" && (r.warnings?.length ?? 0) > 0) ?? [];
  const ignoredSensitive = result?.columns.ignored_sensitive ?? [];
  const notRead = result?.columns.not_read ?? [];
  const entryText = (e: Entry) =>
    e.game ? t(`entry.${e.status}`, { name: `${e.game} - ${e.group ?? ""}` }) : t(`entry.${e.status}`, { name: e.text });

  return (
    <MemberStaffGate next="/work/members/import">
      <div className="mx-auto max-w-3xl space-y-5">
        <Link href="/work/members" className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" />
          {t("back")}
        </Link>
        <div>
          <h1 className="flex items-center gap-2 font-heading text-2xl font-bold">
            <FileSpreadsheet className="h-6 w-6 text-emerald-600" />
            {t("title")}
          </h1>
          <p className="text-base text-muted-foreground">{t("intro")}</p>
        </div>

        <Step n={1} title={t("step1")} active={!file}>
          <p className="mb-3 text-base">{t("step1Body")}</p>
          <label className="mb-3 block">
            <span className="mb-1 block text-base font-semibold">{t("eventLabel")}</span>
            <select
              value={eventSlug}
              onChange={(e) => {
                const next = e.target.value;
                setEventSlug(next);
                setResult(null);
                if (file) void send(file, "preview", onMatch, next);
              }}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            >
              <option value="">{t("noEvent")}</option>
              {events.map((f) => (
                <option key={f.slug} value={f.slug ?? ""}>
                  {pickField(locale, f, "title")}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-base text-muted-foreground">{eventSlug ? t("eventHint") : t("noEventHint")}</span>
          </label>
          {eventSlug && (
            <div className="mb-3 flex flex-col gap-3 rounded-xl border border-primary/40 bg-primary/5 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 space-y-1">
                <p className="font-heading text-base font-bold text-foreground">
                  {tRegExcel("useEventExcelImporter")}
                </p>
                <p className="text-base text-muted-foreground">
                  {tRegExcel("useEventExcelImporterHint")}
                </p>
              </div>
              <Link
                href={deskHref(eventSlug, "files")}
                className="inline-flex min-h-12 shrink-0 items-center justify-center gap-2 rounded-xl bg-primary px-4 text-base font-bold text-primary-foreground hover:opacity-95"
              >
                {tRegExcel("openEventExcelImporter")}
                <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
              </Link>
            </div>
          )}
          <a
            href={`/api/v1/admin/members/import/sample/${eventSlug ? `?event=${encodeURIComponent(eventSlug)}` : ""}`}
            download="members-sample.xlsx"
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 font-semibold hover:border-primary"
          >
            <Download className="h-4 w-4" />
            {t("downloadSample")}
          </a>
        </Step>

        <Step n={2} title={t("step2")} active={!saved}>
          <label className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-border p-4 text-center hover:border-primary">
            <Upload className="h-6 w-6 text-primary" />
            <span className="text-base font-semibold">{file ? file.name : t("chooseFile")}</span>
            <span className="text-muted-foreground">{t("fileTypes")}</span>
            <input
              type="file"
              className="sr-only"
              onChange={(e) => {
                const chosen = e.target.files?.[0] ?? null;
                setFile(chosen);
                setResult(null);
                if (chosen) void send(chosen, "preview");
              }}
            />
          </label>
          {busy && <p className="mt-3 text-base">{t("reading")}</p>}
          {error && <p role="alert" className="mt-3 text-base font-semibold text-destructive">{error}</p>}
        </Step>

        {result && counts && !saved && (
          <Step n={3} title={t("step3")} active>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Tile label={t("countNew")} value={counts.new} tone="emerald" />
              <Tile label={t("countUpdate")} value={counts.update} tone="sky" />
              <Tile label={t("countSame")} value={counts.same + counts.skip} tone="stone" />
              <Tile label={t("countProblem")} value={counts.problem} tone="rose" />
            </div>
            {hasEntries && eventSlug && (
              <p className="mt-3 rounded-lg bg-stone-50 px-3 py-2 text-base font-semibold text-stone-900 dark:bg-stone-950/40 dark:text-stone-200">
                {t("entriesNew", { count: counts.entries_new })}
              </p>
            )}

            {existing > 0 && (
              <fieldset className="mt-4 space-y-2">
                <legend className="mb-1 text-base font-semibold">{t("existingQuestion", { count: existing })}</legend>
                {(["update", "skip"] as const).map((choice) => (
                  <label key={choice} className="flex min-h-12 items-center gap-3 rounded-lg border border-border px-3">
                    <input
                      type="radio"
                      name="on-match"
                      checked={onMatch === choice}
                      onChange={() => {
                        setOnMatch(choice);
                        if (file) void send(file, "preview", choice);
                      }}
                      className="h-5 w-5"
                    />
                    <span className="text-base">{t(`existing.${choice}`)}</span>
                  </label>
                ))}
              </fieldset>
            )}

            {ignoredSensitive.length > 0 && (
              <p className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
                {t("ignoredSensitive", { columns: ignoredSensitive.join(", ") })}
              </p>
            )}

            {notRead.length > 0 && (
              <p className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
                {t("notRead", { count: notRead.length, sheets: notRead.join(", ") })}
              </p>
            )}

            {result.columns.unknown.length > 0 && (
              <p className="mt-4 text-base text-muted-foreground">{t("unknownColumns", { columns: result.columns.unknown.join(", ") })}</p>
            )}

            {warningRows.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold text-amber-700 dark:text-amber-400">{t("warningsTitle")}</h3>
                {warningRows.slice(0, 50).map((r) => (
                  <div key={rowOf(r)} className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-base dark:border-amber-900 dark:bg-amber-950/40">
                    <p className="font-semibold">
                      {t("rowLabel", { row: rowOf(r) })} · {r.name}
                      {r.village_unit ? ` (${r.village_unit})` : ""}
                    </p>
                    <ul className="mt-1 space-y-0.5">
                      {(r.warnings ?? []).map((w, i) => {
                        if (w.code === "entry_limit_exceeded") {
                          const wRec = w as Record<string, unknown>;
                          const rawBucket = String(wRec.bucket ?? "sports").toLowerCase();
                          const bucketLabel =
                            rawBucket === "cultural"
                              ? tReq("bucketCultural")
                              : rawBucket === "total"
                                ? tReq("bucketTotal")
                                : tReq("bucketSports");
                          const combined = Number(wRec.combined ?? 0);
                          const limit = Number(wRec.limit ?? 0);
                          return (
                            <li key={i} className="pt-1">
                              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-400 bg-amber-100 px-3 py-1 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-900/50 dark:text-amber-100">
                                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                                {t("warning.entry_limit_exceeded", {
                                  bucket: bucketLabel,
                                  combined,
                                  limit,
                                })}
                              </span>
                            </li>
                          );
                        }
                        if (w.code === "possible_duplicate_row") {
                          return (
                            <li key={i}>
                              {t("warning.possible_duplicate_row", { row: rowOf(w) })}
                            </li>
                          );
                        }
                        if (w.code === "possible_duplicate" || w.code === "phone_conflict") {
                          const detail =
                            [w.existing_name, w.existing_village, w.existing_father]
                              .filter(Boolean)
                              .join(" · ") || "—";
                          return (
                            <li key={i}>
                              {t(`warning.${w.code}`, {
                                name: w.existing_name ?? "",
                                village: w.existing_village ?? "",
                                father: w.existing_father ?? "",
                                detail,
                              })}
                            </li>
                          );
                        }
                        return (
                          <li key={i}>
                            {t.has(`warning.${w.code}`)
                              ? t(`warning.${w.code}`, {
                                  name: w.existing_name ?? "",
                                  village: w.existing_village ?? "",
                                  father: w.existing_father ?? "",
                                  row: w.row ?? 0,
                                })
                              : w.code}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            )}

            {problems.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold text-rose-700 dark:text-rose-400">{t("problemsTitle")}</h3>
                {problems.map((r) => (
                  <div key={rowOf(r)} className="rounded-lg border border-rose-200 bg-rose-50 p-3 dark:border-rose-900 dark:bg-rose-950/40">
                    <p className="font-semibold">
                      {t("rowLabel", { row: rowOf(r) })}
                      {r.name ? ` · ${r.name}` : ""}
                    </p>
                    <ul>
                      {r.problems.map((p, i) => (
                        <li key={i}>{problemText(p)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
                <p className="text-muted-foreground">{t("problemsHint")}</p>
              </div>
            )}

            {lookingRows.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold text-amber-800 dark:text-amber-300">
                  {t("lookingSectionTitle", { count: lookingRows.reduce((s, x) => s + x.items.length, 0) })}
                </h3>
                <p className="text-muted-foreground">{t("lookingSectionHint")}</p>
                {lookingRows.slice(0, 50).map(({ row, items }) => (
                  <div key={rowOf(row)} className="rounded-lg border border-amber-300 bg-amber-50/60 p-3 dark:border-amber-800 dark:bg-amber-950/30">
                    <p className="font-semibold">
                      {t("rowLabel", { row: rowOf(row) })}
                      {row.name ? ` · ${row.name}` : ""}
                      {row.village_unit ? ` (${row.village_unit})` : ""}
                    </p>
                    <ul>
                      {items.map((e, i) => (
                        <li key={i}>{entryText(e)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}

            {entryIssues.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold text-amber-700 dark:text-amber-400">{t("entryIssuesTitle")}</h3>
                {entryIssues.slice(0, 50).map(({ row, bad }) => (
                  <div key={rowOf(row)} className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/40">
                    <p className="font-semibold">
                      {t("rowLabel", { row: rowOf(row) })}
                      {row.name ? ` · ${row.name}` : ""}
                    </p>
                    <ul>
                      {bad.map((e, i) => (
                        <li key={i}>{entryText(e)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
                <p className="text-muted-foreground">{t("entryIssuesHint")}</p>
              </div>
            )}

            {updates.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold">{t("updatesTitle")}</h3>
                {updates.slice(0, 50).map((r) => (
                  <div key={rowOf(r)} className="rounded-lg border border-border p-3 text-base">
                    <span className="font-semibold">{r.existing_name || r.name}</span>
                    {" · "}
                    {t("willChange", { fields: r.changes.map(fieldName).join(", ") })}
                  </div>
                ))}
              </div>
            )}

            <Button size="lg" className="mt-5" disabled={busy || willDo === 0} onClick={() => file && void send(file, "import")}>
              {willDo === 0
                ? t("nothingToImport")
                : willSave === 0
                  ? t("importEntriesButton", { count: counts.entries_new })
                  : t("importButton", { count: willSave })}
            </Button>
          </Step>
        )}

        {saved && counts && (
          <Step n={4} title={t("step4")} active>
            <p className="flex items-center gap-2 text-lg font-semibold text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="h-6 w-6" />
              {t("done", { added: counts.new, updated: counts.update })}
            </p>
            {counts.entries_new > 0 && <p className="mt-2 text-base">{t("doneEntries", { count: counts.entries_new })}</p>}
            {counts.problem > 0 && <p className="mt-2 text-base">{t("doneProblems", { count: counts.problem })}</p>}
            {result.uploads_of && <p className="mt-2 text-base">{t("wrongFile")}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href="/work/members" className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 font-semibold text-primary-foreground">
                {t("seeMembers")}
              </Link>
              {result.uploads_of && (
                <Link
                  href={deskHref(result.uploads_of, "files", { part: "past" })}
                  className="inline-flex min-h-12 items-center rounded-lg border border-border px-4 font-semibold hover:border-primary"
                >
                  {t("toUploads")}
                </Link>
              )}
              <Button
                size="lg"
                variant="outline"
                onClick={() => {
                  setFile(null);
                  setResult(null);
                }}
              >
                {t("another")}
              </Button>
            </div>
          </Step>
        )}
      </div>
    </MemberStaffGate>
  );
}

const TONES = {
  emerald: "bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200",
  sky: "bg-sky-50 text-sky-900 dark:bg-sky-950/40 dark:text-sky-200",
  stone: "bg-stone-100 text-stone-800 dark:bg-stone-900 dark:text-stone-200",
  rose: "bg-rose-50 text-rose-900 dark:bg-rose-950/40 dark:text-rose-200",
};

function Tile({ label, value, tone }: { label: string; value: number; tone: keyof typeof TONES }) {
  return (
    <div className={cn("rounded-lg p-3", TONES[tone])}>
      <p className="text-2xl font-extrabold tabular-nums">{value}</p>
      <p className="font-semibold">{label}</p>
    </div>
  );
}

export default function ImportMembersPage() {
  return (
    <React.Suspense fallback={<LoadingBox className="h-56 rounded-xl bg-muted" />}>
      <ImportMembersContent />
    </React.Suspense>
  );
}
