"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { apiFetch, type SelfMemberProfile } from "@moc-community/api-client";

import { useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { plainError } from "@/lib/connection";

export default function ClaimProfilePage() {
  const t = useTranslations("claim");
  const router = useRouter();
  const { session, isLoading, refreshSession } = useAuth();

  const [code, setCode] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [success, setSuccess] = React.useState(false);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/me/claim-profile");
    }
  }, [isLoading, session.authenticated, router]);

  if (isLoading || !session.authenticated) {
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(false);

    const res = await apiFetch<SelfMemberProfile>("/api/v1/me/claim-profile/", {
      method: "POST",
      body: JSON.stringify({ claim_code: code.trim().toUpperCase() }),
    });

    setBusy(false);
    if (!res.ok) {
      setError(plainError(res));
      return;
    }
    setSuccess(true);
    setCode("");
    await refreshSession();
  };

  return (
    <div className="mx-auto max-w-md space-y-5">
      <div className="space-y-2">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p>{t("subtitle")}</p>
      </div>
      {error && (
        <p role="alert" className="border-l-[3px] border-destructive pl-3 font-medium">
          {error}
        </p>
      )}
      {success && (
        <p role="status" className="border-l-[3px] border-success pl-3 font-medium">
          {t("success")}
        </p>
      )}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="claim-code">{t("codeLabel")}</Label>
          <Input
            id="claim-code"
            required
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            className="font-mono uppercase tracking-wider"
          />
        </div>
        <Button type="submit" disabled={busy} className="min-h-13 w-full text-[17px]">
          {busy ? t("claiming") : t("submit")}
        </Button>
      </form>
    </div>
  );
}
