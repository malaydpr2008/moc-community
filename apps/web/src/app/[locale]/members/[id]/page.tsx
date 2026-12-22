"use client";

import type { MemberMedals } from "@moc-community/api-client";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { InningsFiguresCard } from "@/components/domain/events/innings-figures";
import { MedalsList } from "@/components/domain/events/medals-list";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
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
        <p className="text-base text-muted-foreground">{t("signInToSee")}</p>
        <Link href="/auth/login" className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 font-semibold text-primary-foreground">
          {t("signIn")}
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section className="space-y-5">
        <div className="flex items-center gap-4">
          {member?.avatar_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={member.avatar_url} alt="" className="h-16 w-16 rounded-full border border-border object-cover" />
          ) : (
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-accent text-xl font-bold text-accent-foreground">
              {member?.full_name.slice(0, 1).toUpperCase() ?? ""}
            </div>
          )}
          <h1 className={PAGE_TITLE}>{member?.full_name ?? (member === null ? t("notFound") : "")}</h1>
        </div>
        <div className="space-y-3">
          <h2 className="font-heading text-[19px] font-bold">{t("medalsTitle")}</h2>
          <MedalsList memberId={id} onLoaded={setMember} />
          {member && <InningsFiguresCard memberId={id} />}
          {member === null && <p className="text-base text-muted-foreground">{t("notFoundHint")}</p>}
        </div>
      </section>
    </div>
  );
}
