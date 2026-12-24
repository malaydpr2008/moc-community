"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { Head } from "@/components/domain/control/bits";
import { DeskSaid, DeskView, useDesk } from "@/components/domain/control/desk-view";
import { ControlNotes } from "@/components/domain/control/notes";
import type { View } from "@/components/domain/control/use-view";
import { BUTTON, LINE } from "@/components/domain/news/bits";
import { LoadingBox } from "@/components/ui/loading-box";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

/** The controls of one match over a public page (spec 069). After a tap it stays open and says what happened. */
export default function StaffSheet({ slug, view, onChanged }: { slug: string; view: View; onChanged: () => void }) {
  const t = useTranslations("control");
  const desk = useDesk(slug, true, view, () => {
    if (view.id && view.name !== "match") view.swap(`match/${view.id}`);
  });
  const { control, last, trouble } = desk;
  const box = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    // Some browsers answer scrollTo with a promise, which must not become the clean-up of this effect.
    box.current?.scrollTo(0, 0);
  }, [view.name, view.id]);

  // The page below shows it as soon as the server has it, and once more when the sheet closes.
  const tell = React.useRef(onChanged);
  tell.current = onChanged;
  const done = `${last?.id ?? ""}${last?.text ?? ""}`;
  React.useEffect(() => {
    if (!done) return;
    const timer = setTimeout(() => tell.current(), 1_200);
    return () => clearTimeout(timer);
  }, [done]);
  React.useEffect(() => () => tell.current(), []);

  const toMatch = Boolean(view.id) && view.name !== "match";
  return (
    <Sheet open onOpenChange={(open) => !open && view.close()}>
      <SheetContent
        bare
        ref={box}
        aria-describedby={undefined}
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          box.current?.focus();
        }}
        className="block max-w-lg space-y-4 overflow-y-auto overscroll-contain bg-background p-3 pb-10 outline-none"
      >
        <SheetTitle className="sr-only">{t("sheet.title")}</SheetTitle>
        <ControlNotes control={control} trouble={trouble} />
        {!control.board ? (
          <>
            <Head title={t("sheet.title")} onBack={view.close} />
            {!control.problem && <LoadingBox className="h-72 rounded-xl bg-secondary" />}
          </>
        ) : (
          <>
            <DeskSaid desk={desk} />
            <DeskView
              slug={slug}
              desk={desk}
              view={view}
              back={toMatch ? () => view.swap(`match/${view.id}`) : view.close}
              nextMatches={
                <button type="button" onClick={view.close} className={cn(BUTTON, LINE, "w-full")}>
                  {t("sheet.close")}
                </button>
              }
            />
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
