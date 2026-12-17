import { useTranslations } from "next-intl";
import { Trophy, Music, Flame } from "lucide-react";

import { Link } from "@/i18n/routing";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { InstallPwaBanner } from "@/components/domain/install-pwa-banner";

export default function HomePage() {
  const t = useTranslations("home");

  return (
    <div className="space-y-6">
      {/* Branded Welcome Hero */}
      <section className="rounded-2xl bg-gradient-to-br from-orange-600 via-orange-600 to-amber-500 p-6 text-white shadow-sm sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-xs font-bold tracking-wide">
            <Flame className="h-3.5 w-3.5" />
            {t("heroTag")}
          </span>
          <span className="rounded-full border border-white/30 bg-white/15 px-2.5 py-0.5 text-xs font-semibold">
            {t("previewBadge")}
          </span>
        </div>

        <h1 className="mt-3 text-2xl font-extrabold leading-tight sm:text-3xl">
          {t("heroTitle")}
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-orange-50 sm:text-base">{t("heroSubtitle")}</p>

        <div className="mt-5 flex flex-wrap gap-3">
          <Button
            asChild
            className="bg-white text-orange-700 hover:bg-orange-50 dark:bg-white dark:text-orange-700 dark:hover:bg-orange-100"
          >
            <Link href="/events">{t("viewEvents")}</Link>
          </Button>
          <Button
            asChild
            variant="outline"
            className="border-white/40 bg-orange-800/30 text-white hover:bg-orange-800/50 hover:text-white"
          >
            <Link href="/casual">{t("logCasual")}</Link>
          </Button>
        </div>
      </section>

      {/* Install PWA Callout */}
      <InstallPwaBanner />

      {/* Sample Sports & Cultural Preview Cards */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold tracking-tight">{t("previewSectionTitle")}</h2>
          <Badge variant="preview">{t("previewBadge")}</Badge>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {/* Sports Card 1 */}
          <Card className="transition-colors hover:border-orange-300 dark:hover:border-orange-800">
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <Badge variant="sports">
                  <Trophy className="h-3 w-3" />
                  {t("sportsTag")}
                </Badge>
                <Badge variant="preview">{t("previewBadge")}</Badge>
              </div>
              <CardTitle className="pt-2">{t("cards.badmintonTitle")}</CardTitle>
              <CardDescription>{t("cards.badmintonMeta")}</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-sm font-bold tabular-nums text-foreground">
                {t("cards.badmintonScore")}
              </p>
            </CardContent>
          </Card>

          {/* Cultural Card */}
          <Card className="transition-colors hover:border-indigo-300 dark:hover:border-indigo-800">
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <Badge variant="cultural">
                  <Music className="h-3 w-3" />
                  {t("culturalTag")}
                </Badge>
                <Badge variant="preview">{t("previewBadge")}</Badge>
              </div>
              <CardTitle className="pt-2">{t("cards.singingTitle")}</CardTitle>
              <CardDescription>{t("cards.singingMeta")}</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-sm font-bold tabular-nums text-indigo-700 dark:text-indigo-300">
                {t("cards.singingScore")}
              </p>
            </CardContent>
          </Card>

          {/* Sports Card 2 */}
          <Card className="transition-colors hover:border-orange-300 dark:hover:border-orange-800">
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <Badge variant="sports">
                  <Trophy className="h-3 w-3" />
                  {t("sportsTag")}
                </Badge>
                <Badge variant="preview">{t("previewBadge")}</Badge>
              </div>
              <CardTitle className="pt-2">{t("cards.cricketTitle")}</CardTitle>
              <CardDescription>{t("cards.cricketMeta")}</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-sm font-bold tabular-nums text-foreground">
                {t("cards.cricketScore")}
              </p>
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
