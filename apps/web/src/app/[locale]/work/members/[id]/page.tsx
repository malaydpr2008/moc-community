"use client";

import * as React from "react";
import { ArrowLeft } from "lucide-react";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { apiFetch, type AdminMemberProfile } from "@moc-community/api-client";

import { MemberForm } from "@/components/domain/members/member-form";
import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Link, useRouter } from "@/i18n/routing";
import { localDb, type LocalMemberRecord } from "@/lib/offline/db";

export default function EditMemberPage() {
  const t = useTranslations("register");
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = String(params?.id ?? "");
  const [card, setCard] = React.useState<(LocalMemberRecord & { signed_in?: boolean }) | null>(null);
  const [missing, setMissing] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    void (async () => {
      const res = await apiFetch<AdminMemberProfile>(`/api/v1/admin/members/${id}/`);
      if (!active) return;
      if (res.ok && res.data) {
        setCard(res.data as unknown as LocalMemberRecord & { signed_in?: boolean });
        return;
      }
      const local = await localDb.members.get(id).catch(() => undefined);
      if (!active) return;
      if (local) setCard(local);
      else setMissing(true);
    })();
    return () => {
      active = false;
    };
  }, [id]);

  return (
    <MemberStaffGate next={`/work/members/${id}`}>
      <div className="mx-auto max-w-2xl space-y-5">
        <Link href="/work/members" className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" />
          {t("backToList")}
        </Link>
        <div>
          <h1 className="font-heading text-2xl font-bold">{card ? card.full_name : t("editTitle")}</h1>
          {card && (
            <p className="text-base text-muted-foreground">
              {card.signed_in ? t("signedIn") : t("notSignedIn")}
              {card.claim_code && !card.signed_in ? ` · ${t("claimCode")}: ${card.claim_code}` : ""}
            </p>
          )}
        </div>
        {missing && <p className="text-base text-muted-foreground">{t("notFound")}</p>}
        {card && (
          <div className="rounded-xl border border-border bg-card p-5">
            <MemberForm card={card} onSaved={() => router.push("/work/members")} />
          </div>
        )}
      </div>
    </MemberStaffGate>
  );
}
