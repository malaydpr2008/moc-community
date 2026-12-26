"use client";

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import * as React from "react";

import { PageHead, Tabs } from "@/components/domain/event-desk/bits";
import { BringIn } from "@/components/domain/event-desk/files/bring-in";
import { TakeOut } from "@/components/domain/event-desk/files/take-out";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { FinalListsNote } from "@/components/domain/events/final-lists";
import { PastImports } from "@/components/domain/events/past-imports";
import { deskHref, FILES_PARTS, readDesk } from "@/lib/event-desk";

/** Spec 076: games, groups, teams and names come in from a file here, and go out into one. */
export function FilesPage() {
  const t = useTranslations("desk.files");
  const tDesk = useTranslations("desk");
  const search = useSearchParams();
  const { slug, festival, may, reload } = useEventDesk();
  const [uploads, setUploads] = React.useState(0);
  if (!festival) return null;
  if (!may.manage) return <PageHead title={t("title")} sub={tDesk("notYours")} />;
  const { files: part, game } = readDesk(search);
  const href = (p: string) => deskHref(slug, "files", { part: p === "in" ? "" : p, game });
  return (
    <div className="space-y-5">
      <PageHead title={t("title")} />
      <Tabs label={t("title")} on={part} tabs={FILES_PARTS.map((key) => ({ key, href: href(key), text: t(`part.${key}`) }))} />
      <FinalListsNote festival={festival} />
      {/* It stays when somebody looks at another part: the chosen file and the answers are only here. */}
      <div hidden={part !== "in"}>
        <BringIn game={festival.modules.find((m) => m.slug === game) ?? null} onSaved={() => setUploads((n) => n + 1)} />
      </div>
      {part === "out" && <TakeOut game={festival.modules.find((m) => m.slug === game)?.id ?? ""} />}
      {part === "past" && <PastImports slug={slug} refreshKey={uploads} onUndone={reload} empty={t("past.empty")} />}
    </div>
  );
}
