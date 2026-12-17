import * as React from "react";
import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface SectionPlaceholderProps {
  titleKey: "eventsTitle" | "casualTitle" | "directoryTitle" | "profileTitle";
  descriptionKey:
    | "eventsDescription"
    | "casualDescription"
    | "directoryDescription"
    | "profileDescription";
  icon: React.ReactNode;
}

export function SectionPlaceholder({ titleKey, descriptionKey, icon }: SectionPlaceholderProps) {
  const t = useTranslations("placeholders");

  return (
    <Card className="mx-auto max-w-2xl">
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
            {icon}
          </div>
          <Badge variant="preview">{t("comingSoonBadge")}</Badge>
        </div>
        <CardTitle className="pt-3 text-xl">{t(titleKey)}</CardTitle>
        <CardDescription className="text-sm">{t(descriptionKey)}</CardDescription>
      </CardHeader>
      <CardContent />
    </Card>
  );
}
