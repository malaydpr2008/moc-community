"use client";

import {
  ChevronDown,  Eye,
  EyeOff,
  LogIn,
  Pencil,
  Reply,
  Trash2,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { InfoTip } from "@/components/ui/info-tip";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Link, usePathname } from "@/i18n/routing";
import {
  createFestivalFeedback,
  deleteFestivalFeedback,
  fetchFestivalFeedback,
  moderateFestivalFeedback,
  replyFestivalFeedback,
  updateFestivalFeedback,
  type FeedbackListResponse,
  type FeedbackNote,
  type FeedbackTopic,
} from "@/lib/events/sheet-api";
import { replyCode } from "@/lib/events/reply-code";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const TOPICS: FeedbackTopic[] = [
  "IMPROVEMENT",
  "QUESTION",
  "CRITIQUE",
  "APPRECIATION",
];

function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Questions and suggestions stay closed at the end of a page until somebody opens them (spec 038). */
export function EventFeedbackSection(props: { festivalSlug: string; moduleId?: string; moduleName?: string }) {
  const t = useTranslations("eventFeedback");
  const [open, setOpen] = React.useState(false);
  return (
    <div className="border-y border-border">
      <h2>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="flex min-h-14 w-full items-center justify-between gap-3 text-left text-[17px] font-semibold hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {t("heading")}
          <ChevronDown className={cn("h-5 w-5 shrink-0", open && "rotate-180")} aria-hidden="true" />
        </button>
      </h2>
      {open && <FeedbackBody {...props} />}
    </div>
  );
}

function FeedbackBody({
  festivalSlug,
  moduleId,
  moduleName,
}: {
  festivalSlug: string;
  moduleId?: string;
  moduleName?: string;
}) {
  const t = useTranslations("eventFeedback");
  const errorText = useReplyError();
  const locale = useLocale();
  const pathname = usePathname();
  const { session } = useAuth();

  const [data, setData] = React.useState<FeedbackListResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [topicFilter, setTopicFilter] = React.useState<"ALL" | FeedbackTopic>("ALL");
  const [includeHidden, setIncludeHidden] = React.useState(false);

  const [composerTopic, setComposerTopic] = React.useState<FeedbackTopic>("IMPROVEMENT");
  const [composerBody, setComposerBody] = React.useState("");
  const [composerError, setComposerError] = React.useState<string | null>(null);
  const [posting, setPosting] = React.useState(false);

  const [editingNoteId, setEditingNoteId] = React.useState<string | null>(null);
  const [editTopic, setEditTopic] = React.useState<FeedbackTopic>("IMPROVEMENT");
  const [editBody, setEditBody] = React.useState("");
  const [editBusy, setEditBusy] = React.useState(false);
  const [editError, setEditError] = React.useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = React.useState<FeedbackNote | null>(null);
  const [deleting, setDeleting] = React.useState(false);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  const [replyingNoteId, setReplyingNoteId] = React.useState<string | null>(null);
  const [replyText, setReplyText] = React.useState("");
  const [replyBusy, setReplyBusy] = React.useState(false);
  const [replyError, setReplyError] = React.useState<string | null>(null);

  const [moderatingNoteId, setModeratingNoteId] = React.useState<string | null>(null);
  const [moderationReason, setModerationReason] = React.useState("");
  const [moderationBusy, setModerationBusy] = React.useState(false);
  const [moderationError, setModerationError] = React.useState<string | null>(null);

  const [isOffline, setIsOffline] = React.useState(false);

  React.useEffect(() => {
    if (typeof window === "undefined") return;
    const syncOnline = () => setIsOffline(!navigator.onLine);
    syncOnline();
    window.addEventListener("online", syncOnline);
    window.addEventListener("offline", syncOnline);
    return () => {
      window.removeEventListener("online", syncOnline);
      window.removeEventListener("offline", syncOnline);
    };
  }, []);

  React.useEffect(() => {
    if (!deleteTarget) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !deleting) setDeleteTarget(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [deleteTarget, deleting]);

  const loadFeedback = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchFestivalFeedback(festivalSlug, {
        module: moduleId || undefined,
        topic: topicFilter === "ALL" ? undefined : topicFilter,
        include_hidden: includeHidden || undefined,
      });
      if (!res.ok || !res.data) {
        setError(errorText(res, t("loadError")));
        return;
      }
      setData(res.data);
    } catch {
      setError(t("offlineLoadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, moduleId, topicFilter, includeHidden, t, errorText]);

  React.useEffect(() => {
    void loadFeedback();
  }, [loadFeedback]);

  const getTopicLabel = (topic: FeedbackTopic): string => {
    switch (topic) {
      case "IMPROVEMENT":
        return t("topicImprovement");
      case "QUESTION":
        return t("topicQuestion");
      case "CRITIQUE":
        return t("topicCritique");
      case "APPRECIATION":
        return t("topicAppreciation");
    }
  };

  const getTopicBadgeVariant = (topic: FeedbackTopic) => {
    switch (topic) {
      case "IMPROVEMENT":
        return "cultural" as const;
      case "QUESTION":
        return "preview" as const;
      case "CRITIQUE":
        return "outline" as const;
      case "APPRECIATION":
        return "sports" as const;
    }
  };

  const handlePost = async (event: React.FormEvent) => {
    event.preventDefault();
    if (posting) return;
    setComposerError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setComposerError(t("offlineNotice"));
      return;
    }

    const trimmed = composerBody.trim();
    if (trimmed.length < 5) {
      setComposerError(t("bodyTooShort"));
      return;
    }
    if (trimmed.length > 1000) {
      setComposerError(t("bodyTooLong"));
      return;
    }

    setPosting(true);
    try {
      const res = await createFestivalFeedback(festivalSlug, {
        module_id: moduleId ?? null,
        topic: composerTopic,
        body: trimmed,
      });
      if (!res.ok) {
        setComposerError(
          res.status === 429 ? t("rateLimitError") : errorText(res, t("postError")),
        );
        return;
      }
      setComposerBody("");
      await loadFeedback();
    } catch {
      setComposerError(
        typeof navigator !== "undefined" && !navigator.onLine
          ? t("offlineNotice")
          : t("postError"),
      );
    } finally {
      setPosting(false);
    }
  };

  const startEdit = (note: FeedbackNote) => {
    setEditingNoteId(note.id);
    setEditTopic(note.topic);
    setEditBody(note.body);
    setEditError(null);
  };

  const handleSaveEdit = async (noteId: string) => {
    if (editBusy) return;
    setEditError(null);
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setEditError(t("offlineNotice"));
      return;
    }
    const trimmed = editBody.trim();
    if (trimmed.length < 5) {
      setEditError(t("bodyTooShort"));
      return;
    }
    if (trimmed.length > 1000) {
      setEditError(t("bodyTooLong"));
      return;
    }
    setEditBusy(true);
    try {
      const res = await updateFestivalFeedback(noteId, {
        topic: editTopic,
        body: trimmed,
      });
      if (!res.ok) {
        setEditError(errorText(res, t("updateError")));
        return;
      }
      setEditingNoteId(null);
      await loadFeedback();
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setEditError(t("offlineNotice"));
      } else {
        setEditError(t("updateError"));
      }
    } finally {
      setEditBusy(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || deleting) return;
    setDeleteError(null);
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setDeleteError(t("offlineNotice"));
      return;
    }
    setDeleting(true);
    try {
      const res = await deleteFestivalFeedback(deleteTarget.id);
      if (!res.ok) {
        setDeleteError(errorText(res, t("deleteError")));
        return;
      }
      setDeleteTarget(null);
      await loadFeedback();
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setDeleteError(t("offlineNotice"));
      } else {
        setDeleteError(t("deleteError"));
      }
    } finally {
      setDeleting(false);
    }
  };

  const startReply = (note: FeedbackNote) => {
    setReplyingNoteId(note.id);
    setReplyText(note.organizer_reply ?? "");
    setReplyError(null);
  };

  const handleSaveReply = async (noteId: string, text: string) => {
    if (replyBusy) return;
    setReplyError(null);
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setReplyError(t("offlineNotice"));
      return;
    }
    setReplyBusy(true);
    try {
      const res = await replyFestivalFeedback(noteId, text.trim());
      if (!res.ok) {
        setReplyError(errorText(res, t("replyError")));
        return;
      }
      setReplyingNoteId(null);
      await loadFeedback();
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setReplyError(t("offlineNotice"));
      } else {
        setReplyError(t("replyError"));
      }
    } finally {
      setReplyBusy(false);
    }
  };

  const handleModerate = async (note: FeedbackNote) => {
    if (moderationBusy) return;
    setModerationError(null);
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setModerationError(t("offlineNotice"));
      return;
    }
    setModerationBusy(true);
    const nextStatus = note.status === "HIDDEN" ? "VISIBLE" : "HIDDEN";
    try {
      const res = await moderateFestivalFeedback(
        note.id,
        nextStatus,
        moderationReason.trim(),
      );
      if (!res.ok) {
        setModerationError(
          replyCode(res) === "invalid_status"
            ? t("invalidStatusError")
            : errorText(res, t("moderateError")),
        );
        return;
      }
      setModeratingNoteId(null);
      setModerationReason("");
      await loadFeedback();
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setModerationError(t("offlineNotice"));
      } else {
        setModerationError(t("moderateError"));
      }
    } finally {
      setModerationBusy(false);
    }
  };

  const isSignedIn = Boolean(session.authenticated);
  const canPost = isSignedIn || Boolean(data?.can_post);
  const canModerate = Boolean(data?.can_moderate);
  const counts = data?.counts ?? {
    total: 0,
    improvement: 0,
    question: 0,
    critique: 0,
    appreciation: 0,
  };
  const rawPath = pathname || `/events/${festivalSlug}`;
  const localizedPath =
    locale === "hi" && rawPath !== "/hi" && !rawPath.startsWith("/hi/")
      ? `/hi${rawPath}`
      : rawPath;
  const loginNext = encodeURIComponent(localizedPath);

  const topicFilters: Array<{
    key: "ALL" | FeedbackTopic;
    label: string;
    count: number;
  }> = [
    { key: "ALL", label: t("filterAll"), count: counts.total },
    {
      key: "IMPROVEMENT",
      label: t("topicImprovement"),
      count: counts.improvement,
    },
    { key: "QUESTION", label: t("topicQuestion"), count: counts.question },
    { key: "CRITIQUE", label: t("topicCritique"), count: counts.critique },
    {
      key: "APPRECIATION",
      label: t("topicAppreciation"),
      count: counts.appreciation,
    },
  ];

  return (
    <section className="space-y-4 pb-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-1">
          {moduleName && <p className="font-semibold">{t("activityHeading", { module: moduleName })}</p>}
          <InfoTip label={t("infoLabel")} title={t("infoTitle")}>
            <p>{t("infoBody")}</p>
          </InfoTip>
        </div>

        {canModerate ? (
          <Button
            type="button"
            variant={includeHidden ? "default" : "outline"}
            onClick={() => setIncludeHidden((prev) => !prev)}
            className="min-h-12 text-base"
          >
            {includeHidden ? (
              <Eye className="h-5 w-5" aria-hidden="true" />
            ) : (
              <EyeOff className="h-5 w-5" aria-hidden="true" />
            )}
            {includeHidden ? t("showingHidden") : t("showHidden")}
          </Button>
        ) : null}
      </div>

      {/* Topic filter chips */}
      <div className="flex flex-wrap gap-2">
        {topicFilters.map((chip) => (
          <button
            key={chip.key}
            type="button"
            aria-pressed={topicFilter === chip.key}
            onClick={() => setTopicFilter(chip.key)}
            className={cn(
              "inline-flex min-h-12 items-center gap-2 rounded-full border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              topicFilter === chip.key
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-background text-foreground hover:bg-secondary",
            )}
          >
            <span>{chip.label}</span>
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-base",
                topicFilter === chip.key
                  ? "bg-primary-foreground/20 text-primary-foreground"
                  : "bg-secondary text-secondary-foreground",
              )}
            >
              {chip.count}
            </span>
          </button>
        ))}
      </div>

      {/* Composer or signed-out prompt */}
      {canPost ? (
        <form
          onSubmit={handlePost}
          className="space-y-4 rounded-xl border border-border bg-secondary/30 p-4"
        >
          {isOffline ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
            >
              <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("offlineNotice")}</span>
            </div>
          ) : null}

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {TOPICS.map((topic) => (
              <button
                key={topic}
                type="button"
                aria-pressed={composerTopic === topic}
                onClick={() => setComposerTopic(topic)}
                className={cn(
                  "min-h-12 rounded-lg border px-3 py-2 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  composerTopic === topic
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card text-foreground hover:bg-secondary",
                )}
              >
                {getTopicLabel(topic)}
              </button>
            ))}
          </div>

          <div className="space-y-2">
            <Textarea
              value={composerBody}
              onChange={(e) => setComposerBody(e.target.value)}
              maxLength={1000}
              placeholder={t("composerPlaceholder")}
              aria-label={t("composerPlaceholder")}
              className="min-h-28 bg-card text-base"
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-base text-muted-foreground">
              <span>{t("composerHint")}</span>
              <span>{composerBody.length}/1000</span>
            </div>
          </div>

          {composerError ? (
            <div
              role="alert"
              className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
            >
              {composerError}
            </div>
          ) : null}

          <Button
            type="submit"
            disabled={posting || isOffline}
            className="min-h-12 px-6 text-base"
          >
            {posting ? t("posting") : t("postButton")}
          </Button>
        </form>
      ) : (
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-secondary/40 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <p className="text-base font-bold text-foreground">
              {t("signInTitle")}
            </p>
            <p className="text-base text-muted-foreground">{t("signInBody")}</p>
          </div>
          <Button asChild className="min-h-12 shrink-0 px-5 text-base">
            <Link href={`/auth/login?next=${loginNext}`}>
              <LogIn className="h-5 w-5" aria-hidden="true" />
              {t("signInButton")}
            </Link>
          </Button>
        </div>
      )}

      {/* Notes list */}
      {loading ? (
        <div className="space-y-3">
          <div className="h-28 animate-pulse rounded-xl border border-border bg-secondary/50" />
          <LoadingBox className="h-28 rounded-xl border border-border bg-secondary/50" />
        </div>
      ) : error ? (
        <div className="rounded-xl border border-border bg-secondary/30 p-5 text-center">
          <p className="text-base text-foreground">{error}</p>
          <Button
            type="button"
            variant="outline"
            onClick={() => void loadFeedback()}
            className="mt-3 min-h-12 text-base"
          >
            {t("retry")}
          </Button>
        </div>
      ) : !data || data.results.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-8 text-center">
          <p className="text-base font-semibold text-foreground">
            {t("emptyTitle")}
          </p>
          <p className="mt-1 text-base text-muted-foreground">{t("emptyBody")}</p>
        </div>
      ) : (
        <div className="space-y-4">
          {data.results.map((note) => {
            const isEditing = editingNoteId === note.id;
            const isReplying = replyingNoteId === note.id;
            const isModerating = moderatingNoteId === note.id;
            const noteModuleLabel = pick(
              locale,
              note.module_name,
              note.module_name_hi,
            );

            return (
              <article
                key={note.id}
                className={cn(
                  "space-y-3 rounded-xl border p-4",
                  note.status === "HIDDEN"
                    ? "border-dashed border-amber-400 bg-amber-50/40 dark:border-amber-800 dark:bg-amber-950/20"
                    : "border-border bg-background",
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-bold text-foreground">
                        {note.author_name}
                      </span>
                      {note.author_village_unit ? (
                        <span className="text-base text-muted-foreground">
                          · {note.author_village_unit}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-base text-muted-foreground">
                      {formatDateTime(note.created_at, locale)}
                      {note.edited_at ? ` · ${t("editedLabel")}` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={getTopicBadgeVariant(note.topic)}
                      className="text-base"
                    >
                      {getTopicLabel(note.topic)}
                    </Badge>
                    {!moduleId && noteModuleLabel ? (
                      <Badge variant="secondary" className="text-base">
                        {noteModuleLabel}
                      </Badge>
                    ) : null}
                    {note.status === "HIDDEN" ? (
                      <Badge variant="preview" className="text-base">
                        {t("hiddenBadge")}
                      </Badge>
                    ) : null}
                  </div>
                </div>

                {canModerate &&
                note.status === "HIDDEN" &&
                note.moderation_reason ? (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
                    <span className="font-semibold">
                      {t("moderationReasonLabel")}:{" "}
                    </span>
                    <span className="whitespace-pre-wrap break-words">
                      {note.moderation_reason}
                    </span>
                  </div>
                ) : null}

                {isEditing ? (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {TOPICS.map((topic) => (
                        <button
                          key={topic}
                          type="button"
                          aria-pressed={editTopic === topic}
                          onClick={() => setEditTopic(topic)}
                          className={cn(
                            "min-h-12 rounded-lg border px-3 py-2 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                            editTopic === topic
                              ? "border-primary bg-primary text-primary-foreground"
                              : "border-border bg-card text-foreground hover:bg-secondary",
                          )}
                        >
                          {getTopicLabel(topic)}
                        </button>
                      ))}
                    </div>
                    <Textarea
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                      maxLength={1000}
                      className="min-h-24 text-base"
                    />
                    {editError ? (
                      <p role="alert" className="text-base text-destructive">
                        {editError}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        disabled={editBusy}
                        onClick={() => void handleSaveEdit(note.id)}
                        className="min-h-12 text-base"
                      >
                        {t("saveButton")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={editBusy}
                        onClick={() => setEditingNoteId(null)}
                        className="min-h-12 text-base"
                      >
                        {t("cancelButton")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <p className="whitespace-pre-wrap break-words text-base leading-relaxed text-foreground">
                    {note.body}
                  </p>
                )}

                {note.organizer_reply ? (
                  <div className="space-y-1.5 rounded-xl border border-primary/30 bg-primary/5 p-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge className="text-base">{t("organizerBadge")}</Badge>
                      {note.replied_by_name ? (
                        <span className="text-base font-semibold text-foreground">
                          {note.replied_by_name}
                        </span>
                      ) : null}
                      {note.replied_at ? (
                        <span className="text-base text-muted-foreground">
                          · {formatDateTime(note.replied_at, locale)}
                        </span>
                      ) : null}
                    </div>
                    <p className="whitespace-pre-wrap break-words text-base leading-relaxed text-foreground">
                      {note.organizer_reply}
                    </p>
                  </div>
                ) : null}

                {isReplying ? (
                  <div className="space-y-3 rounded-xl border border-border bg-secondary/30 p-3">
                    <Textarea
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      maxLength={1000}
                      placeholder={t("replyPlaceholder")}
                      className="min-h-24 bg-card text-base"
                    />
                    {replyError ? (
                      <p role="alert" className="text-base text-destructive">
                        {replyError}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        disabled={replyBusy}
                        onClick={() => void handleSaveReply(note.id, replyText)}
                        className="min-h-12 text-base"
                      >
                        {t("saveReply")}
                      </Button>
                      {note.organizer_reply ? (
                        <Button
                          type="button"
                          variant="outline"
                          disabled={replyBusy}
                          onClick={() => void handleSaveReply(note.id, "")}
                          className="min-h-12 text-base"
                        >
                          {t("clearReply")}
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        disabled={replyBusy}
                        onClick={() => setReplyingNoteId(null)}
                        className="min-h-12 text-base"
                      >
                        {t("cancelButton")}
                      </Button>
                    </div>
                  </div>
                ) : null}

                {isModerating ? (
                  <div className="space-y-3 rounded-xl border border-border bg-secondary/30 p-3">
                    <Input
                      value={moderationReason}
                      onChange={(e) => setModerationReason(e.target.value)}
                      maxLength={300}
                      placeholder={t("moderationReasonPlaceholder")}
                      className="min-h-12 bg-card text-base"
                    />
                    {moderationError ? (
                      <p role="alert" className="text-base text-destructive">
                        {moderationError}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant={note.status === "HIDDEN" ? "default" : "destructive"}
                        disabled={moderationBusy}
                        onClick={() => void handleModerate(note)}
                        className="min-h-12 text-base"
                      >
                        {note.status === "HIDDEN"
                          ? t("confirmRestore")
                          : t("confirmHide")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={moderationBusy}
                        onClick={() => {
                          setModeratingNoteId(null);
                          setModerationReason("");
                        }}
                        className="min-h-12 text-base"
                      >
                        {t("cancelButton")}
                      </Button>
                    </div>
                  </div>
                ) : null}

                {note.is_mine || canModerate ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {note.is_mine && !isEditing ? (
                      <>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => startEdit(note)}
                          className="min-h-12 text-base"
                        >
                          <Pencil className="h-4 w-4" aria-hidden="true" />
                          {t("editButton")}
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => {
                            setDeleteError(null);
                            setDeleteTarget(note);
                          }}
                          className="min-h-12 text-base text-destructive hover:text-destructive"
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                          {t("deleteButton")}
                        </Button>
                      </>
                    ) : null}
                    {canModerate && !isReplying ? (
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => startReply(note)}
                        className="min-h-12 text-base"
                      >
                        <Reply className="h-4 w-4" aria-hidden="true" />
                        {note.organizer_reply
                          ? t("editReplyButton")
                          : t("replyButton")}
                      </Button>
                    ) : null}
                    {canModerate && !isModerating ? (
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          setModeratingNoteId(note.id);
                          setModerationReason("");
                          setModerationError(null);
                        }}
                        className="min-h-12 text-base"
                      >
                        {note.status === "HIDDEN" ? (
                          <>
                            <Eye className="h-4 w-4" aria-hidden="true" />
                            {t("restoreButton")}
                          </>
                        ) : (
                          <>
                            <EyeOff className="h-4 w-4" aria-hidden="true" />
                            {t("hideButton")}
                          </>
                        )}
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </article>
            );
          })}
        </div>
      )}

      {/* Delete confirmation modal */}
      {deleteTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="feedback-delete-title"
            className="w-full max-w-md space-y-4 rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
          >
            <h3
              id="feedback-delete-title"
              className="text-lg font-bold text-foreground"
            >
              {t("deleteConfirmTitle")}
            </h3>
            <p className="text-base leading-relaxed text-muted-foreground">
              {t("deleteConfirmBody")}
            </p>
            {deleteError ? (
              <p role="alert" className="text-base text-destructive">
                {deleteError}
              </p>
            ) : null}
            <div className="flex flex-col gap-3 sm:flex-row-reverse">
              <Button
                type="button"
                variant="destructive"
                disabled={deleting}
                onClick={() => void handleConfirmDelete()}
                className="min-h-12 flex-1 text-base"
              >
                {deleting ? t("deleting") : t("confirmDelete")}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={deleting}
                onClick={() => setDeleteTarget(null)}
                className="min-h-12 flex-1 text-base"
              >
                {t("cancelButton")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
