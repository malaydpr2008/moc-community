"use client";

import * as React from "react";
import { ShieldAlert } from "lucide-react";
import { useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRouter } from "@/i18n/routing";
import { isMemberStaff } from "@/lib/roles";

/** Shows its children only to Admins, Organizers and Member managers (spec 010). */
export function MemberStaffGate({ next, children }: { next: string; children: React.ReactNode }) {
  const t = useTranslations("work");
  const router = useRouter();
  const { session, isLoading } = useAuth();

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace(`/auth/login?next=${encodeURIComponent(next)}`);
  }, [isLoading, session.authenticated, router, next]);

  if (isLoading || !session.authenticated) return null;
  if (!isMemberStaff(session.profile?.roles)) {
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
  return <>{children}</>;
}
