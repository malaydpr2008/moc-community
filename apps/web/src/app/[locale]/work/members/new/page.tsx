"use client";

import * as React from "react";
import { ArrowLeft, CheckCircle2 } from "lucide-react";
import { useTranslations } from "next-intl";

import { MemberForm, type SavedCard } from "@/components/domain/members/member-form";
import { MemberStaffGate } from "@/components/domain/members/member-staff-gate";
import { Link, useRouter } from "@/i18n/routing";

export default function AddMemberPage() {
  const t = useTranslations("register");
  const router = useRouter();
  const [added, setAdded] = React.useState<SavedCard[]>([]);

  return (
    <MemberStaffGate next="/work/members/new">
      <div className="mx-auto max-w-2xl space-y-5">
        <Link href="/work/members" className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" />
          {t("backToList")}
        </Link>
        <div>
          <h1 className="font-heading text-2xl font-bold">{t("addTitle")}</h1>
          <p className="text-base text-muted-foreground">{t("addIntro")}</p>
        </div>
        {added.length > 0 && (
          <div role="status" className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
            <p className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-5 w-5" />
              {t("savedCount", { count: added.length })}
            </p>
            <p className="mt-1 text-sm">{added.map((a) => a.full_name).join(", ")}</p>
          </div>
        )}
        <div className="rounded-xl border border-border bg-card p-5">
          <MemberForm
            onSaved={(saved, addNext) => {
              setAdded((list) => [...list, saved]);
              if (!addNext) router.push("/work/members");
            }}
          />
        </div>
      </div>
    </MemberStaffGate>
  );
}
