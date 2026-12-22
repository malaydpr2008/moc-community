import { WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";

import { ReloadWhenOnline } from "@/components/domain/reload-when-online";
import { Link } from "@/i18n/routing";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function OfflinePage() {
  const t = useTranslations("offlinePage");

  return (
    <Card className="mx-auto max-w-lg text-center">
      <ReloadWhenOnline />
      <CardHeader className="items-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-secondary text-muted-foreground">
          <WifiOff className="h-6 w-6" />
        </div>
        <Badge variant="secondary" className="mt-2">
          {t("badge")}
        </Badge>
        <CardTitle className="pt-2 text-xl">{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent>
        <Button asChild>
          <Link href="/">{t("backHome")}</Link>
        </Button>
      </CardContent>
    </Card>
  );
}
