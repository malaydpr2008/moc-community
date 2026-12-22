"use client";

import * as React from "react";
import { Plus } from "lucide-react";
import { useTranslations } from "next-intl";

import { BirthDateField } from "@/components/domain/birth-date-field";
import { Field, INPUT, QUIET_BUTTON, Segments } from "@/components/domain/events/signup/parts";
import type { RequiredDetail } from "@/lib/events/signup";

export const EMPTY_FORM = {
  fullName: "",
  fatherName: "",
  gender: "",
  dob: "",
  approxAge: "",
  villageUnit: "",
  district: "",
  phone: "",
  email: "",
  submittedByName: "",
  submittedByPhone: "",
  correctionNote: "",
};
export type FormState = typeof EMPTY_FORM;

export const FIELD_ID: Record<RequiredDetail, string> = {
  father_or_spouse_name: "intake-father-name",
  village_unit: "intake-village-unit",
  phone: "intake-phone",
  age: "intake-dob",
  gender: "intake-gender",
};

/** The details of the person who takes part: all of them, or only those the card lacks. */
export function PersonFields({
  form,
  set,
  bad,
  asked,
  phoneHint,
  phoneOptional,
  withMore,
  allOptional,
}: {
  form: FormState;
  set: (patch: Partial<FormState>) => void;
  bad: (field: RequiredDetail | "full_name") => boolean;
  /** Null asks everything. */
  asked: readonly string[] | null;
  phoneHint: string;
  phoneOptional: boolean;
  withMore: boolean;
  allOptional: boolean;
}) {
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const [more, setMore] = React.useState(false);
  const shows = (field: string) => asked === null || asked.includes(field);
  const showMore = more || Boolean(form.email || form.district);

  return (
    <div className="space-y-4.5">
      {shows("full_name") && (
        <Field label={t("fullName")}>
          <input
            id="intake-full-name"
            name="full_name"
            type="text"
            autoComplete="off"
            aria-invalid={bad("full_name")}
            value={form.fullName}
            onChange={(e) => set({ fullName: e.target.value })}
            className={INPUT}
          />
        </Field>
      )}
      {shows("father_or_spouse_name") && (
        <Field label={t("fatherName")} optional={allOptional}>
          <input
            id={FIELD_ID.father_or_spouse_name}
            name="father_or_spouse_name"
            type="text"
            autoComplete="off"
            aria-invalid={bad("father_or_spouse_name")}
            value={form.fatherName}
            onChange={(e) => set({ fatherName: e.target.value })}
            className={INPUT}
          />
        </Field>
      )}
      {shows("village_unit") && (
        <Field label={t("village")} hint={t("publicHint")} optional={allOptional}>
          <input
            id={FIELD_ID.village_unit}
            name="village_unit"
            type="text"
            aria-invalid={bad("village_unit")}
            value={form.villageUnit}
            onChange={(e) => set({ villageUnit: e.target.value })}
            className={INPUT}
          />
        </Field>
      )}
      {shows("gender") && (
        <Segments
          id={FIELD_ID.gender}
          label={!allOptional ? ti("gender") : `${ti("gender")} (${t("optional")})`}
          options={[
            { value: "MALE", label: ti("genderMale") },
            { value: "FEMALE", label: ti("genderFemale") },
            { value: "OTHER", label: ti("genderOther") },
          ]}
          isOn={(v) => form.gender === v}
          onPick={(v) => set({ gender: form.gender === v ? "" : v })}
          invalid={bad("gender")}
        />
      )}
      {shows("age") && (
        <BirthDateField
          id={FIELD_ID.age}
          label={!allOptional ? ti("dob") : `${ti("dob")} (${t("optional")})`}
          hint={t("dobHint")}
          invalid={bad("age")}
          value={form.dob}
          onChange={(iso) => set({ dob: iso })}
          ageId="intake-approx-age"
          age={form.approxAge}
          onAgeChange={(years) => set({ approxAge: years })}
        />
      )}
      {shows("phone") && (
        <Field label={t("phone")} hint={phoneHint} optional={phoneOptional || allOptional}>
          <input
            id={FIELD_ID.phone}
            name="phone"
            type="tel"
            inputMode="tel"
            autoComplete="off"
            aria-invalid={bad("phone")}
            value={form.phone}
            onChange={(e) => set({ phone: e.target.value })}
            className={INPUT}
          />
        </Field>
      )}
      {withMore && !showMore && (
        <button type="button" onClick={() => setMore(true)} className={QUIET_BUTTON}>
          <Plus className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("moreDetails")}
        </button>
      )}
      {withMore && showMore && (
        <>
          <Field label={t("emailLabel")} hint={t("emailWhy")} optional>
            <input
              id="intake-email"
              name="email"
              type="email"
              inputMode="email"
              autoComplete="off"
              value={form.email}
              onChange={(e) => set({ email: e.target.value })}
              className={INPUT}
            />
          </Field>
          <Field label={ti("district")} optional>
            <input
              id="intake-district"
              name="district"
              type="text"
              value={form.district}
              onChange={(e) => set({ district: e.target.value })}
              className={INPUT}
            />
          </Field>
        </>
      )}
    </div>
  );
}
