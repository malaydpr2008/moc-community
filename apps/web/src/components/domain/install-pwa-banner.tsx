"use client";

import * as React from "react";
import { Download, X } from "lucide-react";
import { useTranslations } from "next-intl";

import { useInstall } from "@/components/domain/use-install";
import { Button } from "@/components/ui/button";

export function InstallPwaBanner() {
  const t = useTranslations("install");
  const { installed, isIos, canInstall, install } = useInstall();
  const [dismissed, setDismissed] = React.useState(false);

  if (dismissed || installed) return null;

  return (
    <div className="rounded-xl bg-accent p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          <p className="text-[17px] font-bold">{t("title")}</p>
          <p className="text-base">
            {isIos && !canInstall ? t("iosTip") : t("description")}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canInstall && (
            <Button type="button" size="sm" onClick={() => void install()} className="min-h-12 px-4 text-base">
              <Download className="h-4 w-4" />
              {t("button")}
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={() => setDismissed(true)}
            aria-label={t("dismiss")}
            className="h-12 w-12"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
