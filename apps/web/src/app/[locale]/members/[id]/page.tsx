"use client";

import type { MemberMedals } from "@moc-community/api-client";
import { ArrowLeft } from "lucide-react";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { InningsFiguresCard } from "@/components/domain/events/innings-figures";
import { MedalsList } from "@/components/domain/events/medals-list";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Link } from "@/i18n/routing";

/** Spec 011 Part C: a member's name, photo and medals (signed-in members; directory people only). */
export default function MemberMedalsPage() {
  const params = useParams<{ id: string }>();
  const id = String(params?.id ?? "");
  const t = useTranslations("winnersPage");
  const { session } = useAuth();
  const [member, setMember] = useState<MemberMedals | null | undefined>(undefined);

  if (!session?.authenticated) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">{t("signInToSee")}</p>
        <Link href="/auth/login" className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 font-semibold text-primary-foreground">
          {t("signIn")}
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link href="/members" className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" />
        {t("backToMembers")}
      </Link>
      <Card>
        <CardHeader className="flex-row items-center gap-4 space-y-0">
          {member?.avatar_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={member.avatar_url} alt="" className="h-16 w-16 rounded-full border border-border object-cover" />
          ) : (
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-accent text-xl font-bold text-accent-foreground">
              {member?.full_name.slice(0, 1).toUpperCase() ?? ""}
            </div>
          )}
          <CardTitle className="text-xl">{member?.full_name ?? (member === null ? t("notFound") : "")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <h2 className="font-heading text-base font-bold">{t("medalsTitle")}</h2>
          <MedalsList memberId={id} onLoaded={setMember} />
          {member && <InningsFiguresCard memberId={id} />}
          {member === null && <p className="text-sm text-muted-foreground">{t("notFoundHint")}</p>}
        </CardContent>
      </Card>
    </div>
  );
}
