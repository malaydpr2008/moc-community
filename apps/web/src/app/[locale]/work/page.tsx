"use client";

import * as React from "react";
import { ShieldAlert, Users } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link, useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function WorkspacePage() {
  const t = useTranslations("work");
  const router = useRouter();
  const { session, isLoading } = useAuth();

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/work");
    }
  }, [isLoading, session.authenticated, router]);

  if (isLoading || !session.authenticated) {
    return null;
  }

  if (!session.has_workspace_access) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <CardHeader className="items-center">
          <ShieldAlert className="h-10 w-10 text-destructive" />
          <CardTitle className="pt-2">{t("accessDeniedTitle")}</CardTitle>
          <CardDescription>{t("accessDeniedBody")}</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Users className="h-5 w-5" />
            </div>
            <CardTitle className="pt-2">{t("membersCardTitle")}</CardTitle>
            <CardDescription>{t("membersCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link href="/work/members">{t("openMembers")}</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
