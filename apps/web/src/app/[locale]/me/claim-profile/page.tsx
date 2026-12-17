"use client";

import * as React from "react";
import { Ticket, ArrowLeft } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type SelfMemberProfile } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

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
      setError(res.error);
      return;
    }
    setSuccess(true);
    setCode("");
    await refreshSession();
  };

  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-xl">
          <Ticket className="h-5 w-5 text-primary" />
          {t("title")}
        </CardTitle>
        <CardDescription>{t("subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}
        {success && (
          <div
            role="status"
            className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
          >
            {t("success")}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="claim-code">{t("codeLabel")}</Label>
            <Input
              id="claim-code"
              required
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder={t("codePlaceholder")}
              className="font-mono uppercase tracking-wider"
            />
          </div>
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? t("claiming") : t("submit")}
          </Button>
        </form>

        <Button asChild variant="ghost" className="w-full">
          <Link href="/me">
            <ArrowLeft className="h-4 w-4" />
            {t("backToProfile")}
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}
