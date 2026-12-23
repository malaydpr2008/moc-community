"use client";

import type { AwardSuggestion, EventAward, EventAwardsPage } from "@moc-community/api-client";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { btn, input, primary } from "@/components/domain/teams/team-bits";
import { Link } from "@/i18n/routing";
import {
  createEventAward,
  deleteEventAward,
  fetchEventAwards,
  updateEventAward,
  type AwardInput,
} from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";
import { plainError } from "@/lib/connection";

/** Spec 018 Part D (FR-007): awards suggested from the figures; the Organizer chooses and publishes. */
export default function EventAwardsPageView() {
  const t = useTranslations("awards");
  const locale = useLocale();
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const { session, isLoading } = useAuth();
  const [page, setPage] = useState<EventAwardsPage | null | undefined>(undefined);
  const [message, setMessage] = useState("");
  const [removed, setRemoved] = useState<EventAward | null>(null);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    const res = await fetchEventAwards(slug);
    if (res.ok || (res.status >= 400 && res.status < 500)) setPage(res.ok ? res.data : null);
  }, [slug]);
  useEffect(() => {
    if (!isLoading && session.authenticated && slug) void load();
  }, [isLoading, session.authenticated, slug, load]);

  if (isLoading || !session.authenticated) return null;
  if (page === undefined) return <LoadingBox className="h-64 rounded-xl bg-secondary" />;
  if (!page || !page.can_edit) return <p className="text-base text-muted-foreground">{t("notAllowed")}</p>;

  const titleField = locale === "hi" ? "title_hi" : "title";
  const run = async (fn: () => Promise<{ ok: boolean; error: string | null }>, done: string) => {
    setMessage("");
    const res = await fn();
    setMessage(res.ok ? done : plainError(res) || t("failed"));
    await load();
  };
  const use = (s: AwardSuggestion) =>
    run(
      () =>
        createEventAward(slug, {
          [titleField]: t(`name.${s.code}`),
          member_id: s.member_id,
          order: page.awards.length,
        }),
      t("added"),
    );
  const taken = new Set(page.awards.map((a) => `${a.member_id}|${a.title || a.title_hi}`));

  return (
    <div className="mx-auto max-w-2xl space-y-6 pb-8">
      <Link
        href={`/work/events/${slug}`}
        className="desk-back inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </Link>
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>

      <section className="space-y-2">
        <h2 className="font-heading text-lg font-bold">{t("suggestionsTitle")}</h2>
        {page.suggestions.length === 0 ? (
          <p className="text-base text-muted-foreground">{t("noSuggestions")}</p>
        ) : (
          <ul className="space-y-2">
            {page.suggestions.map((s) => (
              <li key={s.code} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4">
                <div>
                  <p className="text-sm font-semibold text-primary">{t(`name.${s.code}`)}</p>
                  <p className="text-base font-bold">{s.name}</p>
                  <p className="text-sm text-muted-foreground">{t(`reason.${s.code}`, { ...s })}</p>
                </div>
                <button
                  type="button"
                  className={btn}
                  disabled={taken.has(`${s.member_id}|${t(`name.${s.code}`)}`)}
                  onClick={() => void use(s)}
                >
                  {t("use")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="font-heading text-lg font-bold">{t("listTitle")}</h2>
        {message && <p className="rounded-lg bg-muted px-3 py-2 text-base">{message}</p>}
        {removed && (
          <p className="flex items-center justify-between gap-2 rounded-lg bg-muted px-3 py-2 text-base">
            {t("removed", { title: pickField(locale, removed, "title") })}
            <button
              type="button"
              className={btn}
              onClick={() => {
                const back: AwardInput = {
                  title: removed.title,
                  title_hi: removed.title_hi,
                  member_id: removed.member_id,
                  name: removed.name,
                  name_hi: removed.name_hi,
                  note: removed.note,
                  note_hi: removed.note_hi,
                  published: removed.published,
                  order: removed.order,
                };
                setRemoved(null);
                void run(() => createEventAward(slug, back), t("restored"));
              }}
            >
              {t("undo")}
            </button>
          </p>
        )}
        {page.awards.length === 0 && <p className="text-base text-muted-foreground">{t("none")}</p>}
        {page.awards.map((a) => (
          <AwardCard
            key={a.id}
            award={a}
            players={page.players}
            onSave={(body) => run(() => updateEventAward(a.id, body), t("saved"))}
            onDelete={() => {
              if (!window.confirm(t("confirmDelete", { title: pickField(locale, a, "title") }))) return;
              void (async () => {
                const res = await deleteEventAward(a.id);
                if (res.ok) setRemoved(a);
                await load();
              })();
            }}
          />
        ))}
        {adding ? (
          <AwardCard
            award={{ id: "", title: "", title_hi: "", member_id: null, name: "", name_hi: "", winner_name: "", winner_name_hi: "", note: "", note_hi: "", published: false, order: page.awards.length }}
            players={page.players}
            onSave={(body) => {
              void run(() => createEventAward(slug, { ...body, order: page.awards.length }), t("added")).then(() =>
                setAdding(false),
              );
            }}
            onDelete={() => setAdding(false)}
          />
        ) : (
          <button type="button" className={btn} onClick={() => setAdding(true)}>
            <Plus className="h-4 w-4" />
            {t("add")}
          </button>
        )}
      </section>
    </div>
  );
}

function AwardCard({
  award,
  players,
  onSave,
  onDelete,
}: {
  award: EventAward;
  players: EventAwardsPage["players"];
  onSave: (body: AwardInput) => void;
  onDelete: () => void;
}) {
  const t = useTranslations("awards");
  const [draft, setDraft] = useState({
    title: award.title ?? "",
    title_hi: award.title_hi ?? "",
    member_id: award.member_id ?? "",
    name: award.member_id ? "" : award.name ?? "",
    name_hi: award.member_id ? "" : award.name_hi ?? "",
    note: award.note ?? "",
    note_hi: award.note_hi ?? "",
  });
  const set = (k: keyof typeof draft) => (e: { target: { value: string } }) => setDraft({ ...draft, [k]: e.target.value });
  const body = (): AwardInput => ({
    ...draft,
    member_id: draft.member_id || null,
    name: draft.member_id ? "" : draft.name,
    name_hi: draft.member_id ? "" : draft.name_hi,
  });
  return (
    <div className="space-y-3 rounded-xl border border-border bg-card p-4">
      <div className="flex items-center justify-between gap-2">
        <span className={award.published ? "text-sm font-semibold text-emerald-700 dark:text-emerald-400" : "text-sm font-semibold text-muted-foreground"}>
          {award.published ? t("shown") : t("hidden")}
        </span>
        <button type="button" aria-label={t("delete")} className={btn} onClick={onDelete}>
          <Trash2 className="h-4 w-4" />
        </button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-sm font-semibold">{t("titleEn")}</span>
          <input className={input} value={draft.title} onChange={set("title")} />
        </label>
        <label className="block space-y-1">
          <span className="text-sm font-semibold">{t("titleHi")}</span>
          <input className={input} lang="hi" value={draft.title_hi} onChange={set("title_hi")} />
        </label>
      </div>
      <label className="block space-y-1">
        <span className="text-sm font-semibold">{t("who")}</span>
        <select className={input} value={draft.member_id} onChange={set("member_id")}>
          <option value="">{t("someoneElse")}</option>
          {players.map((p) => (
            <option key={p.member_id} value={p.member_id}>
              {p.name}
            </option>
          ))}
        </select>
      </label>
      {!draft.member_id && (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{t("nameAsWritten")}</span>
            <input className={input} value={draft.name} onChange={set("name")} />
          </label>
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{t("nameHi")}</span>
            <input className={input} lang="hi" value={draft.name_hi} onChange={set("name_hi")} />
          </label>
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-sm font-semibold">{t("noteEn")}</span>
          <input className={input} value={draft.note} onChange={set("note")} />
        </label>
        <label className="block space-y-1">
          <span className="text-sm font-semibold">{t("noteHi")}</span>
          <input className={input} lang="hi" value={draft.note_hi} onChange={set("note_hi")} />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} onClick={() => onSave(body())}>
          {t("save")}
        </button>
        <button type="button" className={btn} onClick={() => onSave({ ...body(), published: !award.published })}>
          {award.published ? t("hide") : t("publish")}
        </button>
      </div>
    </div>
  );
}
