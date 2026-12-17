"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { Mail, KeyRound } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type AuthSession } from "@moc-community/api-client";

import { useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";

export default function LoginPage() {
  const t = useTranslations("auth");
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshSession } = useAuth();

  const nextPath = searchParams.get("next") || "/me";

  const [email, setEmail] = React.useState("");
  const [code, setCode] = React.useState("");
  const [step, setStep] = React.useState<"email" | "code">("email");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const handleRequestCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await apiFetch<{ detail: string }>("/api/v1/auth/otp/request/", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setStep("code");
  };

  const handleVerifyCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await apiFetch<AuthSession>("/api/v1/auth/otp/verify/", {
      method: "POST",
      body: JSON.stringify({ email, code }),
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    await refreshSession();
    router.replace(nextPath.startsWith("/") ? nextPath : "/me");
  };

  const googleUrl = `/accounts/google/login/?next=${encodeURIComponent(nextPath)}`;

  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle className="text-xl">{t("title")}</CardTitle>
        <CardDescription>{t("subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <Button asChild variant="outline" className="w-full">
          <a href={googleUrl}>{t("continueGoogle")}</a>
        </Button>

        <div className="relative flex items-center justify-center">
          <Separator />
          <span className="absolute bg-card px-2 text-xs text-muted-foreground">
            {t("orDivider")}
          </span>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        {step === "email" ? (
          <form onSubmit={handleRequestCode} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="login-email">{t("emailLabel")}</Label>
              <Input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t("emailPlaceholder")}
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              <Mail className="h-4 w-4" />
              {busy ? t("sending") : t("sendCode")}
            </Button>
          </form>
        ) : (
          <form onSubmit={handleVerifyCode} className="space-y-4">
            <p className="rounded-lg bg-accent px-3 py-2 text-xs text-accent-foreground">
              {t("codeSentInfo")}
            </p>
            <div className="space-y-1.5">
              <Label htmlFor="login-code">{t("codeLabel")}</Label>
              <Input
                id="login-code"
                type="text"
                inputMode="numeric"
                pattern="\d{6}"
                maxLength={6}
                required
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder={t("codePlaceholder")}
                className="text-center font-mono text-lg tracking-widest tabular-nums"
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              <KeyRound className="h-4 w-4" />
              {busy ? t("verifying") : t("verifyAndSignIn")}
            </Button>
            <Button
              type="button"
              variant="ghost"
              className="w-full"
              onClick={() => {
                setStep("email");
                setCode("");
                setError(null);
              }}
            >
              {t("useDifferentEmail")}
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
