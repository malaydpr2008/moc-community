"use client";

import type { CleanUpPreview } from "@moc-community/api-client";
import { Check, Trash2, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useSync } from "@/components/domain/sync-provider";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

const COUNTS = ["games", "entries", "matches", "requests", "people"] as const;
const KNOWN_ERRORS = ["wrong_name", "changed"];

interface Answer {
  ok: boolean;
  data: CleanUpPreview | null;
  errorBody?: Record<string, unknown> | null;
}

/**
 * Deleting for good (ADR 0011): first the list of what goes, then the event's name typed by hand.
 * `load` and `run` must stay the same between renders, so that the list is not fetched again.
 */
export function CleanUpForm({
  event,
  button,
  load,
  run,
  children,
}: {
  /** Its name is typed to confirm, in either language. */
  event: { title?: string; title_hi?: string };
  button: string;
  load: () => Promise<Answer>;
  run: (confirm: string, seen: string) => Promise<Answer>;
  children?: React.ReactNode;
}) {
  const t = useTranslations("cleanUp");
  const locale = useLocale();
  const { isOnline, syncNow } = useSync();
  const [preview, setPreview] = React.useState<CleanUpPreview | null>(null);
  const [typed, setTyped] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [done, setDone] = React.useState(false);

  const refresh = React.useCallback(async () => {
    const res = await load();
    setPreview(res.ok && res.data ? res.data : null);
    if (!res.ok) setError("loadFailed");
  }, [load]);

  React.useEffect(() => {
    let active = true;
    void load().then((res) => {
      if (!active) return;
      setPreview(res.ok && res.data ? res.data : null);
      setError(res.ok ? null : "loadFailed");
    });
    return () => {
      active = false;
    };
  }, [load]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!preview) return;
    setBusy(true);
    setError(null);
    const res = await run(typed, preview.seen);
    if (res.ok) {
      setDone(true);
      void syncNow();
    } else {
      const code = String(res.errorBody?.code ?? "");
      setError(KNOWN_ERRORS.includes(code) ? code : "failed");
      if (code === "changed") await refresh();
    }
    setBusy(false);
  };

  if (done) {
    return (
      <div role="status" className="space-y-3 rounded-xl bg-secondary p-5">
        <p className="flex items-center gap-2 text-lg font-bold">
          <Check className="h-6 w-6 text-success" aria-hidden="true" />
          {t("done")}
        </p>
        <p>{t("doneHint")}</p>
        <Link href="/work/events" className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4">
          {t("toEvents")}
        </Link>
      </div>
    );
  }

  const plain = (text?: string) => (text ?? "").trim().replace(/\s+/g, " ").toLowerCase();
  const same = plain(typed) !== "" && [plain(event.title), plain(event.title_hi)].includes(plain(typed));

  return (
    <form onSubmit={submit} className="space-y-6">
      {children}
      <section className="space-y-2" aria-live="polite">
        <h2 className="font-heading text-xl font-bold">{t("whatGoes")}</h2>
        {preview ? (
          <ul data-testid="clean-up-list" className="divide-y divide-border border-y border-border">
            {preview.events.length > 0 && (
              <li className="py-3">
                {t("count.events", { count: preview.events.length })}
                <span className="block break-words text-muted-foreground">{preview.events.join(", ")}</span>
              </li>
            )}
            {COUNTS.filter((key) => preview[key] > 0).map((key) => (
              <li key={key} className="py-3">
                {t(`count.${key}`, { count: preview[key] })}
              </li>
            ))}
            {preview.teams.length > 0 && (
              <li className="py-3">
                {t("count.teams", { count: preview.teams.length })}
                <span className="block break-words text-muted-foreground">{preview.teams.join(", ")}</span>
              </li>
            )}
            <li className="py-3 text-muted-foreground">{t("andTheRest")}</li>
          </ul>
        ) : (
          !error && <LoadingBox className="h-40 rounded-xl bg-secondary" />
        )}
      </section>

      <div className="space-y-2">
        <Label htmlFor="clean-up-name">{t("typeName", { name: pickField(locale, event, "title") })}</Label>
        <Input
          id="clean-up-name"
          value={typed}
          autoComplete="off"
          onChange={(e) => setTyped(e.target.value)}
          className="min-h-12"
        />
        <p className="font-semibold text-destructive">{t("cannotUndo")}</p>
      </div>

      {!isOnline && (
        <p className="flex items-center gap-2">
          <WifiOff className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 font-medium text-destructive">
          {t(`error.${error}`)}
        </p>
      )}
      <button
        type="submit"
        disabled={!preview || !same || busy || !isOnline}
        className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-destructive px-5 font-bold text-white disabled:opacity-50 sm:w-auto"
      >
        <Trash2 className="h-5 w-5" aria-hidden="true" />
        {busy ? t("deleting") : button}
      </button>
    </form>
  );
}
