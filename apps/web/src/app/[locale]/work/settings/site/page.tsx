"use client";

import * as React from "react";
import { ArrowLeft, Save } from "lucide-react";
import { useTranslations } from "next-intl";
import type { SiteSettings } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { Link, useRouter } from "@/i18n/routing";
import { fetchSiteSettings, updateSiteSettings } from "@/lib/events/api";
import { mediaPath } from "@/lib/site/shared";
import { checkLink } from "@/lib/whatsapp";
import { plainError } from "@/lib/connection";
import { LoadingBox } from "@/components/ui/loading-box";

type TextField =
  | "name_en"
  | "name_hi"
  | "short_name"
  | "tagline_en"
  | "tagline_hi"
  | "about_en"
  | "about_hi"
  | "contact_phone"
  | "whatsapp"
  | "whatsapp_channel"
  | "platform_line_en"
  | "platform_line_hi"
  | "purpose_en"
  | "purpose_hi";

const TEXT_FIELDS: { key: TextField; long?: boolean; max: number; required?: boolean }[] = [
  // Spec 020: English, Hindi or both; at least one name (checked on save).
  { key: "name_en", max: 120 },
  { key: "name_hi", max: 120 },
  { key: "short_name", max: 40 },
  { key: "tagline_en", max: 160 },
  { key: "tagline_hi", max: 160 },
  { key: "about_en", long: true, max: 5000 },
  { key: "about_hi", long: true, max: 5000 },
  { key: "contact_phone", max: 20 },
  { key: "whatsapp", max: 20 },
  { key: "whatsapp_channel", max: 300 },
  // Spec 036: what this website is, on About, shared messages and printed papers.
  { key: "platform_line_en", max: 120 },
  { key: "platform_line_hi", max: 120 },
  { key: "purpose_en", long: true, max: 5000 },
  { key: "purpose_hi", long: true, max: 5000 },
];

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

/** The samaj's own name, logo, cover and About text (spec 015 FR-008); Admins only. */
export default function SiteSettingsPage() {
  const t = useTranslations("siteSettings");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const [values, setValues] = React.useState<Record<TextField, string> | null>(null);
  const [current, setCurrent] = React.useState<SiteSettings | null>(null);
  const [logo, setLogo] = React.useState<File | null>(null);
  const [cover, setCover] = React.useState<File | null>(null);
  const [coverage, setCoverage] = React.useState(true);
  const [saving, setSaving] = React.useState(false);
  const [message, setMessage] = React.useState<{ ok: boolean; text: string } | null>(null);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace("/auth/login?next=/work/settings/site");
  }, [isLoading, session.authenticated, router]);

  React.useEffect(() => {
    if (!session.is_global_admin) return;
    void fetchSiteSettings().then((res) => {
      if (!res.ok || !res.data) return;
      setCurrent(res.data);
      setCoverage(res.data.coverage_front_page !== false);
      const data = res.data;
      setValues(
        Object.fromEntries(TEXT_FIELDS.map(({ key }) => [key, String(data[key] ?? "")])) as Record<
          TextField,
          string
        >,
      );
    });
  }, [session.is_global_admin]);

  if (isLoading || !session.authenticated) return null;
  if (!session.is_global_admin) {
    return <p className="rounded-xl border border-border bg-card p-6 text-sm">{t("adminsOnly")}</p>;
  }
  if (!values) return <LoadingBox className="h-64 rounded-xl border border-border bg-card" />;

  const pickImage = (setter: (f: File | null) => void) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    if (file && file.size > MAX_IMAGE_BYTES) {
      setMessage({ ok: false, text: t("imageTooLarge") });
      e.target.value = "";
      setter(null);
      return;
    }
    setter(file);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!values.name_en.trim() && !values.name_hi.trim()) {
      setMessage({ ok: false, text: t("needOneName") });
      return;
    }
    const channel = checkLink("channel", values.whatsapp_channel);
    if (channel.problem) {
      setMessage({ ok: false, text: t(`channelProblem.${channel.problem}`) });
      return;
    }
    setSaving(true);
    setMessage(null);
    const form = new FormData();
    for (const { key } of TEXT_FIELDS) form.append(key, values[key].trim());
    form.set("whatsapp_channel", channel.link);
    if (logo) form.append("logo", logo);
    if (cover) form.append("cover", cover);
    const res = await updateSiteSettings(form);
    setSaving(false);
    if (res.ok && res.data) {
      setCurrent(res.data);
      setValues({ ...values, whatsapp_channel: channel.link });
      setLogo(null);
      setCover(null);
      setMessage({ ok: true, text: t("saved") });
      router.refresh();
    } else {
      setMessage({ ok: false, text: plainError(res) || t("saveFailed") });
    }
  };

  /** Spec 075: off means the front page of before. Saved at once and alone, because it is for a moment when something is wrong. */
  const switchCoverage = async (on: boolean) => {
    setCoverage(on);
    setSaving(true);
    setMessage(null);
    const form = new FormData();
    form.set("coverage_front_page", String(on));
    const res = await updateSiteSettings(form);
    setSaving(false);
    if (!res.ok) setCoverage(!on);
    setMessage(res.ok ? { ok: true, text: t("saved") } : { ok: false, text: plainError(res) || t("saveFailed") });
  };

  const logoUrl = mediaPath(current?.logo_url);
  const coverUrl = mediaPath(current?.cover_url);

  return (
    <form onSubmit={handleSubmit} className="mx-auto max-w-3xl space-y-6">
      <Link
        href="/work"
        className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </Link>
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        {TEXT_FIELDS.map(({ key, long, max, required }) => (
          <div key={key} className={long ? "space-y-1.5 sm:col-span-2" : "space-y-1.5"}>
            <Label htmlFor={key}>
              {t(`fields.${key}`)}
              {required ? " *" : ""}
            </Label>
            {long ? (
              <Textarea
                id={key}
                rows={6}
                maxLength={max}
                value={values[key]}
                onChange={(e) => setValues({ ...values, [key]: e.target.value })}
              />
            ) : (
              <Input
                id={key}
                maxLength={max}
                required={required}
                value={values[key]}
                onChange={(e) => setValues({ ...values, [key]: e.target.value })}
              />
            )}
            <p className="text-xs text-muted-foreground">{t(`hints.${key}`)}</p>
            {key === "whatsapp_channel" && current?.whatsapp_channel && (
              <a
                href={current.whatsapp_channel}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-12 items-center text-base font-semibold text-primary underline underline-offset-4"
              >
                {t("tryChannel")}
              </a>
            )}
          </div>
        ))}

        <div className="space-y-1.5">
          <Label htmlFor="logo">{t("fields.logo")}</Label>
          {logoUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={logoUrl} alt="" className="h-16 w-16 rounded-xl object-cover" />
          )}
          <Input id="logo" type="file" accept="image/*" onChange={pickImage(setLogo)} />
          <p className="text-xs text-muted-foreground">{t("hints.logo")}</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="cover">{t("fields.cover")}</Label>
          {coverUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={coverUrl} alt="" className="aspect-[16/7] w-full rounded-xl object-cover" />
          )}
          <Input id="cover" type="file" accept="image/*" onChange={pickImage(setCover)} />
          <p className="text-xs text-muted-foreground">{t("hints.cover")}</p>
        </div>
      </div>

      {message && (
        <p
          role="status"
          className={message.ok ? "text-sm font-semibold text-emerald-700" : "text-sm font-semibold text-destructive"}
        >
          {message.text}
        </p>
      )}

      <Button type="submit" disabled={saving} className="min-h-12">
        <Save className="h-4 w-4" />
        {saving ? t("saving") : t("save")}
      </Button>
      <p className="text-xs text-muted-foreground">{t("refreshNote")}</p>
      <label className="flex min-h-14 cursor-pointer items-center justify-between gap-4 border-t border-border pt-5">
        <span>
          <span className="block font-semibold">{t("fields.coverage_front_page")}</span>
          <span className="block text-muted-foreground">{t("hints.coverage_front_page")}</span>
        </span>
        <Switch
          checked={coverage}
          disabled={saving}
          onCheckedChange={(on) => void switchCoverage(on)}
          aria-label={t("fields.coverage_front_page")}
        />
      </label>
    </form>
  );
}
