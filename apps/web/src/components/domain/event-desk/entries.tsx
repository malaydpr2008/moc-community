"use client";

import { ClipboardCheck, Download, Printer } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, PageHead, Tabs } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { EventPeoplePage } from "@/components/domain/events/event-people";
import { FinalListsNote, FinalListsSwitch } from "@/components/domain/events/final-lists";
import { IntakeRequestsTab } from "@/components/domain/events/intake-requests-tab";
import { RegistrationExcelPanel } from "@/components/domain/events/registration-excel-panel";
import { VerificationSummaryPanel } from "@/components/domain/events/verification-summary-panel";
import { useRouter } from "@/i18n/routing";
import { deskHref, gameHref, readDesk } from "@/lib/event-desk";
import { downloadBracketsExcel } from "@/lib/events/ops-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** All draws of the event in one file. */
function BracketsExcel({ slug }: { slug: string }) {
  const t = useTranslations("bracketExcel");
  const { say } = useEventDesk();
  const [busy, setBusy] = React.useState(false);
  const get = async () => {
    setBusy(true);
    const res = await downloadBracketsExcel(slug).catch(() => ({ ok: false, status: 0 }));
    setBusy(false);
    if (res.ok) say(t("exportDone"));
    else say(null, t(res.status === 401 ? "downloadUnauthorized" : res.status === 403 ? "downloadForbidden" : "exportFailed"));
  };
  return (
    <Do icon={Download} disabled={busy} onClick={() => void get()}>
      {t("exportAll")}
    </Do>
  );
}

function ListsPart() {
  const t = useTranslations("desk.lists");
  const locale = useLocale();
  const router = useRouter();
  const { slug, festival, may, changed, reload } = useEventDesk();
  const [summary, setSummary] = React.useState(false);
  if (!festival) return null;
  const openGroup = (group: string) => {
    const game = festival.modules.find((m) => m.categories.some((c) => c.id === group));
    if (game) router.push(gameHref(slug, game.slug ?? "", "entries", group));
  };
  return (
    <div className="space-y-6">
      <div className={cn("space-y-6", summary && "print:hidden")}>
        <FinalListsNote festival={festival} />
        <RegistrationExcelPanel festivalSlug={slug} modules={festival.modules} onImported={reload} onSelectCategory={openGroup} more={<BracketsExcel slug={slug} />} />
        {may.manage && <FinalListsSwitch festival={festival} onChanged={changed} />}
      </div>
      <section className="space-y-3">
        <div className="flex flex-wrap gap-2.5 print:hidden">
          <Do icon={ClipboardCheck} aria-expanded={summary} onClick={() => setSummary((v) => !v)}>
            {t(summary ? "summaryClose" : "summary")}
          </Do>
          <Go href={`/events/${slug}/participants/print`} icon={Printer}>
            {t("printList")}
          </Go>
          <Go href={`/work/events/${slug}/print-checkin`} icon={Printer}>
            {t("printCheckin")}
          </Go>
        </div>
        {summary && (
          <VerificationSummaryPanel
            slug={slug}
            eventTitle={pickField(locale, festival, "title")}
            onJumpTab={(next) => router.push(next === "requests" ? deskHref(slug, "entries") : deskHref(slug, "games"))}
          />
        )}
      </section>
    </div>
  );
}

/** Everything about who takes part: what waits for an answer, all people once, and the lists from and to Excel. */
export function EntriesPage() {
  const t = useTranslations("desk.entries");
  const tDesk = useTranslations("desk");
  const search = useSearchParams();
  const desk = useEventDesk();
  const { slug, festival, may, waiting, board, find } = desk;
  if (!festival) return null;
  if (!may.manage) return <PageHead title={t("title")} sub={tDesk("notYours")} />;
  const part = readDesk(search).entries;
  const href = (p: string) => deskHref(slug, "entries", { part: p === "requests" ? "" : p });
  return (
    <div className="space-y-4">
      <PageHead title={t("title")} />
      <Tabs
        label={t("title")}
        on={part}
        tabs={[
          { key: "requests", href: href("requests"), text: waiting.all ? t("requestsCount", { count: waiting.all }) : t("requests") },
          { key: "people", href: href("people"), text: board ? t("peopleCount", { count: board.people }) : t("people") },
          { key: "lists", href: href("lists"), text: t("lists") },
        ]}
      />
      {part === "requests" && (
        <IntakeRequestsTab
          festivalId={festival.id}
          slug={slug}
          canOverrideCap={may.manage}
          pendingEditsCount={waiting.edits}
          pendingClaimsCount={waiting.claims}
          pendingNominationsCount={waiting.nominations}
          onChanged={(c) => desk.setWaitingEntries(c.waiting)}
          onEditCountsChange={desk.onEditCounts}
          onClaimCountsChange={desk.onClaimCounts}
          onNominationCountsChange={desk.onNominationCounts}
          onRefreshEditsCount={desk.refreshEdits}
          onRefreshExtraCounts={desk.refreshOthers}
        />
      )}
      {part === "people" && <EventPeoplePage slug={slug} embedded find={find} />}
      {part === "lists" && <ListsPart />}
    </div>
  );
}
