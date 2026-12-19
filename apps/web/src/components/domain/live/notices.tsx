"use client";

import * as React from "react";
import { Megaphone, Pencil, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { EventNotice } from "@moc-community/api-client";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { useAuth } from "@/components/domain/auth-provider";
import { createNotice, fetchNotices, removeNotice, updateNotice } from "@/lib/events/api";
import { agoParts, clockTime } from "@/lib/live";
import type { LocalModuleRecord } from "@/lib/offline/db";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** The latest notice as a band on top; red when Important (spec 019 US2). */
export function NoticeBand({ notices }: { notices: EventNotice[] }) {
  const locale = useLocale();
  const t = useTranslations("live.notices");
  const notice = notices.find((n) => n.important) ?? notices[0];
  if (!notice) return null;
  return (
    <div
      role={notice.important ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-xl px-4 py-3 text-sm font-semibold",
        notice.important
          ? "bg-red-600 text-white"
          : "border border-orange-200 bg-orange-50 text-orange-900 dark:border-orange-900 dark:bg-orange-950/50 dark:text-orange-100",
      )}
    >
      <Megaphone className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p className="min-w-0 flex-1 whitespace-pre-line">{pick(locale, notice.text, notice.text_hi)}</p>
      <span className="shrink-0 text-xs font-medium opacity-80">
        {notice.important ? `${t("important")} · ` : ""}
        {clockTime(locale, notice.created_at)}
      </span>
    </div>
  );
}

function NoticeForm({
  slug,
  modules,
  editing,
  onDone,
}: {
  slug: string;
  modules: LocalModuleRecord[];
  editing: EventNotice | null;
  onDone: () => void;
}) {
  const t = useTranslations("live.notices");
  const tBi = useTranslations("bilingual");
  const locale = useLocale();
  const [text, setText] = React.useState(editing?.text ?? "");
  const [textHi, setTextHi] = React.useState(editing?.text_hi ?? "");
  const [important, setImportant] = React.useState(editing?.important ?? false);
  const [moduleId, setModuleId] = React.useState(
    modules.find((m) => m.slug === editing?.module_slug)?.id ?? "",
  );
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasOneOfTwo(text, textHi)) {
      setError(tBi("needOne"));
      return;
    }
    setBusy(true);
    const payload = { text: text.trim(), text_hi: textHi.trim(), important, module_id: moduleId || null };
    const res = editing ? await updateNotice(editing.id, payload) : await createNotice(slug, payload);
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setText("");
    setTextHi("");
    setImportant(false);
    setModuleId("");
    setError(null);
    onDone();
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-border bg-background p-4">
      <BilingualField
        id={editing ? `notice-${editing.id}` : "notice-new"}
        label={editing ? t("editTitle") : t("postTitle")}
        hint={t("hint")}
        multiline
        maxLength={500}
        en={text}
        hi={textHi}
        onEn={setText}
        onHi={setTextHi}
      />
      <div className="flex flex-wrap items-center gap-4">
        <label className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold">
          <input
            type="checkbox"
            checked={important}
            onChange={(e) => setImportant(e.target.checked)}
            className="h-5 w-5 accent-red-600"
          />
          {t("markImportant")}
        </label>
        {modules.length > 0 && (
          <select
            value={moduleId}
            onChange={(e) => setModuleId(e.target.value)}
            aria-label={t("activity")}
            className="min-h-11 rounded-lg border border-border bg-background px-3 text-sm"
          >
            <option value="">{t("noActivity")}</option>
            {modules.map((m) => (
              <option key={m.id} value={m.id}>
                {pickField(locale, m, "name")}
              </option>
            ))}
          </select>
        )}
        <button
          type="submit"
          disabled={busy}
          className="ml-auto inline-flex min-h-11 items-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-50"
        >
          {editing ? t("save") : t("post")}
        </button>
        {editing && (
          <button type="button" onClick={onDone} className="min-h-11 px-2 text-sm font-semibold text-muted-foreground">
            {t("cancel")}
          </button>
        )}
      </div>
      {error && <p className="text-sm font-semibold text-destructive">{error}</p>}
    </form>
  );
}

/** All notices, newest first; Organizers and Editors post, edit and remove them here. */
export function NoticesPanel({
  slug,
  notices,
  modules,
  onChanged,
}: {
  slug: string;
  notices: EventNotice[];
  modules: LocalModuleRecord[];
  onChanged: () => void;
}) {
  const t = useTranslations("live.notices");
  const locale = useLocale();
  const { session } = useAuth();
  const [canPost, setCanPost] = React.useState(false);
  const [editing, setEditing] = React.useState<EventNotice | null>(null);

  React.useEffect(() => {
    if (!session.authenticated) {
      setCanPost(false);
      return;
    }
    let active = true;
    void fetchNotices(slug).then((res) => active && setCanPost(Boolean(res.ok && res.data?.can_post)));
    return () => {
      active = false;
    };
  }, [slug, session.authenticated]);

  if (!canPost && notices.length === 0) return null;

  const remove = async (notice: EventNotice) => {
    if (!window.confirm(t("confirmRemove"))) return;
    const res = await removeNotice(notice.id);
    if (res.ok) onChanged();
  };

  return (
    <section aria-labelledby="notices-title" className="space-y-3">
      <h2 id="notices-title" className="flex items-center gap-2 font-heading text-lg font-bold">
        <Megaphone className="h-5 w-5 text-primary" />
        {t("title")}
      </h2>
      {canPost && !editing && <NoticeForm slug={slug} modules={modules} editing={null} onDone={onChanged} />}
      <ul className="space-y-2">
        {notices.map((n) =>
          editing?.id === n.id ? (
            <li key={n.id}>
              <NoticeForm
                slug={slug}
                modules={modules}
                editing={n}
                onDone={() => {
                  setEditing(null);
                  onChanged();
                }}
              />
            </li>
          ) : (
            <li
              key={n.id}
              className={cn(
                "rounded-xl border bg-card p-3 text-sm",
                n.important ? "border-red-300 dark:border-red-900" : "border-border",
              )}
            >
              <div className="flex items-start gap-3">
                <p className="min-w-0 flex-1 whitespace-pre-line font-medium">{pick(locale, n.text, n.text_hi)}</p>
                {canPost && (
                  <div className="flex shrink-0 gap-1">
                    <button
                      type="button"
                      onClick={() => setEditing(n)}
                      aria-label={t("edit")}
                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg hover:bg-secondary"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => void remove(n)}
                      aria-label={t("remove")}
                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-destructive hover:bg-secondary"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                {n.important && <span className="mr-2 font-bold text-red-600">{t("important")}</span>}
                {pick(locale, n.module_name, n.module_name_hi) && `${pick(locale, n.module_name, n.module_name_hi)} · `}
                <NoticeTime iso={n.created_at} />
                {n.edited_at ? ` · ${t("edited")}` : ""}
              </p>
            </li>
          ),
        )}
      </ul>
    </section>
  );
}

function NoticeTime({ iso }: { iso: string }) {
  const t = useTranslations("live");
  const locale = useLocale();
  const ago = agoParts(iso);
  if (ago.unit === "h" && ago.n >= 12) return <>{clockTime(locale, iso)}</>;
  return <>{t(`ago.${ago.unit}`, { n: ago.n })}</>;
}
