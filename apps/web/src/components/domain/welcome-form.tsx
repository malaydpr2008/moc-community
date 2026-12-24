"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { missingFields, safePath, type JoinField } from "@/lib/join";
import { normalizePhone } from "@/lib/members";
import { enqueueMemberMutation, saveAnswer } from "@/lib/offline/sync-client";
import { LoadingBox } from "@/components/ui/loading-box";

export function WelcomeForm() {
  const t = useTranslations("join");
  const locale = useLocale();
  const { session, isLoading, refreshSession } = useAuth();
  const { syncNow, refreshLocalState } = useSync();
  const next = safePath(useSearchParams().get("next"), locale === "hi" ? "/hi" : "/");
  // What was missing when the page opened: saving must not make a field disappear while it is on the screen.
  const [ask, setAsk] = React.useState<JoinField[] | null>(null);
  const [name, setName] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [problem, setProblem] = React.useState<JoinField | "save" | null>(null);
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => {
    if (isLoading || ask) return;
    if (!session.profile) {
      window.location.replace(
        `${locale === "hi" ? "/hi" : ""}/auth/login?next=${encodeURIComponent(next)}`,
      );
      return;
    }
    const missing = missingFields(session.profile);
    if (missing.length === 0) window.location.replace(next);
    else setAsk(missing);
  }, [isLoading, session.profile, ask, next, locale]);

  const profile = session.profile;
  if (!ask || !profile) return <LoadingBox className="mx-auto h-72 max-w-md rounded-xl bg-secondary" />;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const number = normalizePhone(phone);
    if (ask.includes("name") && name.trim().length < 2) return setProblem("name");
    if (ask.includes("phone") && !number) return setProblem("phone");
    setProblem(null);
    setBusy(true);
    const payload = {
      ...(ask.includes("name") ? { full_name: name.trim() } : {}),
      ...(ask.includes("phone") ? { phone: number ?? "" } : {}),
    };
    try {
      const item = await enqueueMemberMutation({
        entityId: profile.id,
        shown: profile,
        baseVersion: profile.version ?? 1,
        payload,
        localRecord: { ...profile, ...payload, id: profile.id, scope: "self" },
        summary: `${name.trim() || profile.full_name} (Profile)`,
      });
      await refreshLocalState();
      await syncNow();
      if (await saveAnswer(item.mutation_id)) {
        await refreshSession(); // The card may have changed meanwhile.
        throw new Error("not saved");
      }
      await refreshSession();
      window.location.assign(next);
    } catch {
      setProblem("save");
      setBusy(false);
    }
  };

  const hasName = !ask.includes("name");
  return (
    <form onSubmit={save} noValidate className="mx-auto max-w-md space-y-5">
      <div className="space-y-1.5">
        <h1 className={PAGE_TITLE}>
          {hasName ? t("hello", { name: (profile.full_name ?? "").trim().split(/\s+/)[0] ?? "" }) : t("welcome")}
        </h1>
        <p className="text-[17px]">{t(ask.length === 2 ? "askBoth" : hasName ? "askPhone" : "askName")}</p>
      </div>
      {ask.includes("name") && (
        <div className="space-y-1.5">
          <Label htmlFor="join-name" className="text-base">
            {t("name")}
          </Label>
          <Input
            id="join-name"
            autoComplete="name"
            maxLength={150}
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={problem === "name"}
            aria-describedby={problem === "name" ? "join-problem" : undefined}
            className="min-h-13 text-[17px]"
          />
        </div>
      )}
      {ask.includes("phone") && (
        <div className="space-y-1.5">
          <Label htmlFor="join-phone" className="text-base">
            {t("phone")}
          </Label>
          <Input
            id="join-phone"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            maxLength={20}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            aria-invalid={problem === "phone"}
            aria-describedby={problem === "phone" ? "join-problem join-phone-why" : "join-phone-why"}
            className="min-h-13 text-[17px]"
          />
          <p id="join-phone-why" className="text-muted-foreground">
            {t("phoneWhy")}
          </p>
        </div>
      )}
      {problem && (
        <p id="join-problem" role="alert" className="border-l-[3px] border-destructive pl-3 font-medium">
          {t(`problem.${problem}`)}
        </p>
      )}
      <Button type="submit" disabled={busy} className="min-h-13 w-full text-[17px] font-bold">
        {t(busy ? "saving" : "save")}
      </Button>
      <a href={next} className="flex min-h-12 items-center justify-center font-semibold underline underline-offset-4">
        {t("later")}
      </a>
    </form>
  );
}
