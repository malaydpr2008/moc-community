"use client";

import * as React from "react";
import { Check, Copy, Megaphone, Pencil, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { apiFetch, type EventNotice } from "@moc-community/api-client";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { useAuth } from "@/components/domain/auth-provider";
import { Words } from "@/components/domain/coverage/words";
import { orOffline } from "@/lib/connection";
import { fetchNotices, removeNotice } from "@/lib/events/api";
import { formatCircularShareText } from "@/lib/events/print-share";
import { agoParts, clockTime } from "@/lib/live";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type NoticeModule = { id: string; slug?: string; name?: string; name_hi?: string };

/** The latest notice as a band on top; red when Important (spec 019 US2). */
export function NoticeBand({ notices }: { notices: EventNotice[] }) {
  const locale = useLocale();
  const t = useTranslations("live.notices");
  const tCirc = useTranslations("circulars");
  const notice = notices.find((n) => n.important) ?? notices[0];
  if (!notice) return null;
  const noticeTitle = pick(locale, notice.title ?? "", notice.title_hi ?? "");
  const circularNo = (notice.circular_number ?? "").trim();
  return (
    <div
      role={notice.important ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-xl px-4 py-3 text-base font-semibold",
        notice.important
          ? "bg-red-600 text-white"
          : "bg-accent text-accent-foreground",
      )}
    >
      <Megaphone className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1 gap-3 sm:flex">
        <div className="min-w-0 flex-1 space-y-1">
          {(circularNo || noticeTitle) && (
            <p className="break-words font-bold">
              {circularNo ? `${tCirc("circularPrefix", { number: circularNo })}${noticeTitle ? " · " : ""}` : ""}
              {noticeTitle}
            </p>
          )}
          <Words text={pick(locale, notice.text, notice.text_hi)} className="font-medium" />
        </div>
        {/* On a phone below the words: beside them it would leave a narrow column. */}
        <p className="shrink-0 font-medium max-sm:mt-1">
          {notice.important ? `${t("important")} · ` : ""}
          {clockTime(locale, notice.created_at)}
        </p>
      </div>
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
  modules: NoticeModule[];
  editing: EventNotice | null;
  onDone: () => void;
}) {
  const t = useTranslations("live.notices");
  const tCirc = useTranslations("circulars");
  const tBi = useTranslations("bilingual");
  const locale = useLocale();
  const [circularNumber, setCircularNumber] = React.useState(editing?.circular_number ?? "");
  const [title, setTitle] = React.useState(editing?.title ?? "");
  const [titleHi, setTitleHi] = React.useState(editing?.title_hi ?? "");
  const [text, setText] = React.useState(editing?.text ?? "");
  const [textHi, setTextHi] = React.useState(editing?.text_hi ?? "");
  const [important, setImportant] = React.useState(editing?.important ?? false);
  // Null until staff choose one: an edit then leaves the notice's activity as it is.
  const [chosenModule, setChosenModule] = React.useState<string | null>(null);
  const linked = editing?.module_slug;
  const moduleId =
    chosenModule ?? (linked ? modules.find((m) => m.slug === linked)?.id : undefined) ?? "";
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasOneOfTwo(text, textHi)) {
      setError(tBi("needOne"));
      return;
    }
    setBusy(true);
    const payload = {
      circular_number: circularNumber.trim(),
      title: title.trim(),
      title_hi: titleHi.trim(),
      text: text.trim(),
      text_hi: textHi.trim(),
      important,
      ...(editing && chosenModule === null ? {} : { module_id: moduleId || null }),
    };
    const res = await orOffline(
      editing
        ? apiFetch<EventNotice>(`/api/v1/notices/${encodeURIComponent(editing.id)}/`, {
            method: "PATCH",
            body: JSON.stringify(payload),
          })
        : apiFetch<EventNotice>(`/api/v1/festivals/${encodeURIComponent(slug)}/notices/`, {
            method: "POST",
            body: JSON.stringify(payload),
          }),
    );
    setBusy(false);
    if (!res.ok) {
      setError(t(res.error === "offline" ? "offlineError" : "saveError"));
      return;
    }
    setCircularNumber("");
    setTitle("");
    setTitleHi("");
    setText("");
    setTextHi("");
    setImportant(false);
    setChosenModule(null);
    setError(null);
    onDone();
  };

  const formPrefix = editing ? `notice-${editing.id}` : "notice-new";

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-border bg-background p-4">
      <div className="space-y-1.5">
        <label htmlFor={`${formPrefix}-number`} className="text-base font-semibold text-foreground">
          {tCirc("circularNumberLabel")}
        </label>
        <input
          id={`${formPrefix}-number`}
          value={circularNumber}
          onChange={(e) => setCircularNumber(e.target.value)}
          maxLength={40}
          placeholder={tCirc("circularNumberPlaceholder")}
          className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground sm:max-w-xs"
        />
      </div>
      <BilingualField
        id={`${formPrefix}-title`}
        label={tCirc("titleEnLabel")}
        maxLength={160}
        en={title}
        hi={titleHi}
        onEn={setTitle}
        onHi={setTitleHi}
      />
      <BilingualField
        id={formPrefix}
        label={editing ? t("editTitle") : t("postTitle")}
        hint={t("hint")}
        multiline
        maxLength={3000}
        en={text}
        hi={textHi}
        onEn={setText}
        onHi={setTextHi}
      />
      <p className="text-base text-muted-foreground">
        {tCirc("charCount", { count: Math.max(text.length, textHi.length) })}
      </p>
      <div className="flex flex-wrap items-center gap-4">
        <label className="inline-flex min-h-12 items-center gap-2 text-base font-semibold">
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
            onChange={(e) => setChosenModule(e.target.value)}
            aria-label={t("activity")}
            className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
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
          className="ml-auto inline-flex min-h-12 items-center rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground disabled:opacity-50"
        >
          {editing ? t("save") : t("post")}
        </button>
        {editing && (
          <button type="button" onClick={onDone} className="min-h-12 px-3 text-base font-semibold text-muted-foreground">
            {t("cancel")}
          </button>
        )}
      </div>
      {error && <p className="text-base font-semibold text-destructive">{error}</p>}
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
  modules: NoticeModule[];
  onChanged: () => void;
}) {
  const t = useTranslations("live.notices");
  const tCirc = useTranslations("circulars");
  const locale = useLocale();
  const { session } = useAuth();
  const [canPost, setCanPost] = React.useState(false);
  const [editing, setEditing] = React.useState<EventNotice | null>(null);
  const [copiedId, setCopiedId] = React.useState<string | null>(null);

  const handleCopyCircular = async (n: EventNotice) => {
    const shareText = formatCircularShareText({
      circularNumber: n.circular_number,
      title: n.title,
      titleHi: n.title_hi,
      text: n.text,
      textHi: n.text_hi,
      locale,
    });
    try {
      await navigator.clipboard.writeText(shareText);
      setCopiedId(n.id);
      setTimeout(() => {
        setCopiedId((prev) => (prev === n.id ? null : prev));
      }, 2000);
    } catch {
      // Clipboard may be blocked on insecure origins.
    }
  };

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
                "border-t border-border py-4 text-base",
                n.important && "border-t-[3px] border-t-destructive",
              )}
            >
              <div className="space-y-3 sm:flex sm:items-start sm:justify-between sm:gap-3 sm:space-y-0">
                <div className="min-w-0 space-y-1.5 sm:flex-1">
                  {(n.circular_number || n.title || n.title_hi) && (
                    <p className="break-words text-lg font-bold text-foreground">
                      {n.circular_number
                        ? `${tCirc("circularPrefix", { number: n.circular_number })}${
                            pick(locale, n.title ?? "", n.title_hi ?? "") ? " · " : ""
                          }`
                        : ""}
                      {pick(locale, n.title ?? "", n.title_hi ?? "")}
                    </p>
                  )}
                  <p className="whitespace-pre-line break-words font-medium text-foreground">
                    {pick(locale, n.text, n.text_hi)}
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-1">
                  <button
                    type="button"
                    onClick={() => void handleCopyCircular(n)}
                    aria-label={tCirc("copyShare")}
                    className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-base font-semibold text-foreground hover:bg-secondary"
                  >
                    {copiedId === n.id ? (
                      <>
                        <Check className="h-4 w-4" aria-hidden="true" />
                        {tCirc("copiedShare")}
                      </>
                    ) : (
                      <>
                        <Copy className="h-4 w-4" aria-hidden="true" />
                        {tCirc("copyShare")}
                      </>
                    )}
                  </button>
                  {canPost && (
                    <>
                      <button
                        type="button"
                        onClick={() => setEditing(n)}
                        aria-label={t("edit")}
                        className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg hover:bg-secondary"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void remove(n)}
                        aria-label={t("remove")}
                        className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-destructive hover:bg-secondary"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </>
                  )}
                </div>
              </div>
              <p className="mt-2 text-base text-muted-foreground">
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
