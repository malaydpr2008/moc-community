"use client";

import * as React from "react";
import { ArrowLeft, CheckCircle2, Download, FileSpreadsheet, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type MemberImportResult } from "@moc-community/api-client";

import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

type Row = MemberImportResult["rows"][number];
type Problem = Row["problems"][number];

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
export default function ImportMembersPage() {
  const t = useTranslations("register.import");
  const tf = useTranslations("register.form");
  const [file, setFile] = React.useState<File | null>(null);
  const [onMatch, setOnMatch] = React.useState<"update" | "skip">("update");
  const [result, setResult] = React.useState<MemberImportResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  async function send(chosen: File, mode: "preview" | "import", match = onMatch) {
    setBusy(true);
    setError(null);
    const body = new FormData();
    body.set("file", chosen);
    body.set("mode", mode);
    body.set("on_match", match);
    const res = await apiFetch<MemberImportResult & { code?: string }>("/api/v1/admin/members/import/", { method: "POST", body });
    setBusy(false);
    if (!res.ok || !res.data) {
      const code = (res.error ?? "").trim();
      setError(t.has(`fileProblem.${code}`) ? t(`fileProblem.${code}`) : t("fileProblem.unreadable"));
      setResult(null);
      return;
    }
    setResult(res.data);
  }

  const problemText = (p: Problem) => {
    if (p.code === "same_phone" || p.code === "same_email") return t(`problem.${p.code}`, { row: p.row ?? 0 });
    return t(`problem.${p.code}`, { value: p.value ?? "" });
  };

  const fieldName = (name: string) => {
    const map: Record<string, string> = {
      full_name: tf("name"),
      phone: tf("phone"),
      email: tf("email"),
      gender: tf("gender"),
      date_of_birth: tf("dateOfBirth"),
      address: tf("address"),
      work_occupation: tf("occupation"),
    };
    return map[name] ?? name;
  };

  const saved = result?.saved;
  const counts = result?.counts;
  const willSave = counts ? counts.new + counts.update : 0;
  const problems = result?.rows.filter((r) => r.status === "problem") ?? [];
  const updates = result?.rows.filter((r) => r.status === "update") ?? [];
  const existing = counts ? counts.update + counts.same + counts.skip : 0;

  return (
    <MemberStaffGate next="/work/members/import">
      <div className="mx-auto max-w-3xl space-y-5">
        <Link href="/work/members" className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground">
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
          <a
            href="/api/v1/admin/members/import/sample/"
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
            <span className="text-sm text-muted-foreground">{t("fileTypes")}</span>
            <input
              type="file"
              accept=".xlsx,.csv"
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

            {result.columns.unknown.length > 0 && (
              <p className="mt-4 text-sm text-muted-foreground">{t("unknownColumns", { columns: result.columns.unknown.join(", ") })}</p>
            )}

            {problems.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold text-rose-700 dark:text-rose-400">{t("problemsTitle")}</h3>
                {problems.map((r) => (
                  <div key={r.row} className="rounded-lg border border-rose-200 bg-rose-50 p-3 dark:border-rose-900 dark:bg-rose-950/40">
                    <p className="font-semibold">
                      {t("rowLabel", { row: r.row })}
                      {r.name ? ` · ${r.name}` : ""}
                    </p>
                    <ul className="text-sm">
                      {r.problems.map((p, i) => (
                        <li key={i}>{problemText(p)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
                <p className="text-sm text-muted-foreground">{t("problemsHint")}</p>
              </div>
            )}

            {updates.length > 0 && (
              <div className="mt-4 space-y-2">
                <h3 className="font-bold">{t("updatesTitle")}</h3>
                {updates.slice(0, 50).map((r) => (
                  <div key={r.row} className="rounded-lg border border-border p-3 text-sm">
                    <span className="font-semibold">{r.existing_name || r.name}</span>
                    {" · "}
                    {t("willChange", { fields: r.changes.map(fieldName).join(", ") })}
                  </div>
                ))}
              </div>
            )}

            <Button size="lg" className="mt-5" disabled={busy || willSave === 0} onClick={() => file && void send(file, "import")}>
              {willSave === 0 ? t("nothingToImport") : t("importButton", { count: willSave })}
            </Button>
          </Step>
        )}

        {saved && counts && (
          <Step n={4} title={t("step4")} active>
            <p className="flex items-center gap-2 text-lg font-semibold text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="h-6 w-6" />
              {t("done", { added: counts.new, updated: counts.update })}
            </p>
            {counts.problem > 0 && <p className="mt-2 text-base">{t("doneProblems", { count: counts.problem })}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href="/work/members" className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 font-semibold text-primary-foreground">
                {t("seeMembers")}
              </Link>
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
      <p className="text-sm font-semibold">{label}</p>
    </div>
  );
}
