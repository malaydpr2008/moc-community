import assert from "node:assert/strict";
import test from "node:test";

import {
  buildModuleSignature,
  combineModuleNames,
  generateCombinations,
  type CategoryModuleLite,
} from "./category-modules.ts";

const singles: CategoryModuleLite = {
  id: "f1",
  dimension: "FORMAT",
  slug: "singles",
  name: "Singles",
  name_hi: "एकल",
  entry_type: "SOLO",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const doubles: CategoryModuleLite = {
  id: "f2",
  dimension: "FORMAT",
  slug: "doubles",
  name: "Doubles",
  name_hi: "युगल",
  entry_type: "DOUBLES",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const team: CategoryModuleLite = {
  id: "f3",
  dimension: "FORMAT",
  slug: "team",
  name: "Team",
  name_hi: "टीम",
  entry_type: "TEAM",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const mix: CategoryModuleLite = {
  id: "g0",
  dimension: "GROUP",
  slug: "mix",
  name: "Mix",
  name_hi: "मिश्रित",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
  doubles_name: "Mixed",
  doubles_name_hi: "मिश्रित",
};

const men: CategoryModuleLite = {
  id: "g1",
  dimension: "GROUP",
  slug: "men",
  name: "Men",
  name_hi: "पुरुष",
  entry_type: "",
  gender: "MALE",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
  youth_name: "Boys",
  youth_name_hi: "बालक",
};

const women: CategoryModuleLite = {
  id: "g2",
  dimension: "GROUP",
  slug: "women",
  name: "Women",
  name_hi: "महिलाएँ",
  entry_type: "",
  gender: "FEMALE",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
  youth_name: "Girls",
  youth_name_hi: "बालिकाएँ",
};

const openAge: CategoryModuleLite = {
  id: "a1",
  dimension: "AGE_TIER",
  slug: "open",
  name: "Open",
  name_hi: "सभी के लिए",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: true,
};

const u18: CategoryModuleLite = {
  id: "a2",
  dimension: "AGE_TIER",
  slug: "under-18",
  name: "Under 18",
  name_hi: "18 वर्ष से कम",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: 17,
  is_default_neutral: false,
};

const ageMax18: CategoryModuleLite = {
  id: "a3",
  dimension: "AGE_TIER",
  slug: "up-to-18",
  name: "18 & Under",
  name_hi: "18 और उससे कम",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: 18,
  is_default_neutral: false,
};

const u16: CategoryModuleLite = {
  id: "a4",
  dimension: "AGE_TIER",
  slug: "under-16",
  name: "Under 16",
  name_hi: "16 वर्ष से कम",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: 15,
  is_default_neutral: false,
};

const ageMax19: CategoryModuleLite = {
  id: "a5",
  dimension: "AGE_TIER",
  slug: "under-20",
  name: "Under 20",
  name_hi: "20 वर्ष से कम",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: 19,
  is_default_neutral: false,
};

const plus45: CategoryModuleLite = {
  id: "a6",
  dimension: "AGE_TIER",
  slug: "45-plus",
  name: "45+",
  name_hi: "45 वर्ष और ऊपर",
  entry_type: "",
  gender: "",
  age_min: 45,
  age_max: null,
  is_default_neutral: false,
};

const plus60: CategoryModuleLite = {
  id: "a7",
  dimension: "AGE_TIER",
  slug: "60-plus",
  name: "60+",
  name_hi: "60 वर्ष और ऊपर",
  entry_type: "",
  gender: "",
  age_min: 60,
  age_max: null,
  is_default_neutral: false,
};

const plus75: CategoryModuleLite = {
  id: "a8",
  dimension: "AGE_TIER",
  slug: "75-plus",
  name: "75+",
  name_hi: "75 वर्ष और ऊपर",
  entry_type: "",
  gender: "",
  age_min: 75,
  age_max: null,
  is_default_neutral: false,
};

test("combineModuleNames produces all 10 starter combinations in [Group] [Age tier] [Play format] order", () => {
  const cases: Array<{
    format: CategoryModuleLite | null;
    group: CategoryModuleLite | null;
    age: CategoryModuleLite | null;
    name: string;
    nameHi: string;
  }> = [
    { format: singles, group: men, age: openAge, name: "Men Singles", nameHi: "पुरुष एकल" },
    { format: doubles, group: men, age: openAge, name: "Men Doubles", nameHi: "पुरुष युगल" },
    { format: singles, group: women, age: openAge, name: "Women Singles", nameHi: "महिलाएँ एकल" },
    { format: doubles, group: women, age: openAge, name: "Women Doubles", nameHi: "महिलाएँ युगल" },
    { format: doubles, group: mix, age: openAge, name: "Mixed Doubles", nameHi: "मिश्रित युगल" },
    { format: singles, group: men, age: u18, name: "Boys Under 18 Singles", nameHi: "बालक 18 वर्ष से कम एकल" },
    { format: doubles, group: men, age: u18, name: "Boys Under 18 Doubles", nameHi: "बालक 18 वर्ष से कम युगल" },
    { format: singles, group: women, age: u18, name: "Girls Under 18 Singles", nameHi: "बालिकाएँ 18 वर्ष से कम एकल" },
    { format: doubles, group: women, age: u18, name: "Girls Under 18 Doubles", nameHi: "बालिकाएँ 18 वर्ष से कम युगल" },
    { format: singles, group: men, age: plus45, name: "Men 45+ Singles", nameHi: "पुरुष 45 वर्ष और ऊपर एकल" },
  ];

  for (const c of cases) {
    assert.deepEqual(combineModuleNames(c.format, c.group, c.age), {
      name: c.name,
      nameHi: c.nameHi,
    });
  }
});

test("combineModuleNames omits neutral Open when combined and keeps it when selected alone", () => {
  assert.deepEqual(combineModuleNames(null, null, openAge), {
    name: "Open",
    nameHi: "सभी के लिए",
  });
  assert.deepEqual(combineModuleNames(team, mix, openAge), {
    name: "Mix Team",
    nameHi: "मिश्रित टीम",
  });
  assert.deepEqual(combineModuleNames(doubles, women, plus60), {
    name: "Women 60+ Doubles",
    nameHi: "महिलाएँ 60 वर्ष और ऊपर युगल",
  });
  assert.deepEqual(combineModuleNames(team, mix, plus75), {
    name: "Mix 75+ Team",
    nameHi: "मिश्रित 75 वर्ष और ऊपर टीम",
  });
  assert.deepEqual(combineModuleNames(null, null, null), { name: "", nameHi: "" });
});

test("combineModuleNames only omits is_default_neutral on AGE_TIER, never on FORMAT or GROUP", () => {
  const neutralFormat: CategoryModuleLite = {
    ...singles,
    is_default_neutral: true,
  };
  const neutralGroup: CategoryModuleLite = {
    ...mix,
    is_default_neutral: true,
  };
  assert.deepEqual(combineModuleNames(neutralFormat, men, openAge), {
    name: "Men Singles",
    nameHi: "पुरुष एकल",
  });
  assert.deepEqual(combineModuleNames(team, neutralGroup, openAge), {
    name: "Mix Team",
    nameHi: "मिश्रित टीम",
  });
  assert.deepEqual(combineModuleNames(neutralFormat, neutralGroup, openAge), {
    name: "Mix Singles",
    nameHi: "मिश्रित एकल",
  });
  assert.deepEqual(combineModuleNames(neutralFormat, neutralGroup, u18), {
    name: "Mix Under 18 Singles",
    nameHi: "मिश्रित 18 वर्ष से कम एकल",
  });
});

test("combineModuleNames applies youth override for age_max <= 18 and takes priority over doubles", () => {
  const bothOverrides: CategoryModuleLite = {
    ...men,
    youth_name: "Junior Boys",
    youth_name_hi: "कनिष्ठ बालक",
    doubles_name: "Men Pairs",
    doubles_name_hi: "पुरुष जोड़ी",
  };

  assert.deepEqual(combineModuleNames(singles, men, u18), {
    name: "Boys Under 18 Singles",
    nameHi: "बालक 18 वर्ष से कम एकल",
  });
  assert.deepEqual(combineModuleNames(singles, men, ageMax18), {
    name: "Boys 18 & Under Singles",
    nameHi: "बालक 18 और उससे कम एकल",
  });
  assert.deepEqual(combineModuleNames(singles, women, u16), {
    name: "Girls Under 16 Singles",
    nameHi: "बालिकाएँ 16 वर्ष से कम एकल",
  });
  assert.deepEqual(combineModuleNames(doubles, bothOverrides, ageMax18), {
    name: "Junior Boys 18 & Under Doubles",
    nameHi: "कनिष्ठ बालक 18 और उससे कम युगल",
  });
});

test("combineModuleNames uses standard name for non-youth ages (age_max=19, 45+, null)", () => {
  assert.deepEqual(combineModuleNames(singles, men, ageMax19), {
    name: "Men Under 20 Singles",
    nameHi: "पुरुष 20 वर्ष से कम एकल",
  });
  assert.deepEqual(combineModuleNames(singles, women, plus45), {
    name: "Women 45+ Singles",
    nameHi: "महिलाएँ 45 वर्ष और ऊपर एकल",
  });
  assert.deepEqual(combineModuleNames(singles, men, null), {
    name: "Men Singles",
    nameHi: "पुरुष एकल",
  });
});

test("combineModuleNames applies doubles override only for DOUBLES format, not SOLO or TEAM", () => {
  assert.deepEqual(combineModuleNames(doubles, mix, openAge), {
    name: "Mixed Doubles",
    nameHi: "मिश्रित युगल",
  });
  assert.deepEqual(combineModuleNames(doubles, mix, u18), {
    name: "Mixed Under 18 Doubles",
    nameHi: "मिश्रित 18 वर्ष से कम युगल",
  });
  assert.deepEqual(combineModuleNames(doubles, mix, plus45), {
    name: "Mixed 45+ Doubles",
    nameHi: "मिश्रित 45 वर्ष और ऊपर युगल",
  });
  assert.deepEqual(combineModuleNames(singles, mix, openAge), {
    name: "Mix Singles",
    nameHi: "मिश्रित एकल",
  });
  assert.deepEqual(combineModuleNames(team, mix, openAge), {
    name: "Mix Team",
    nameHi: "मिश्रित टीम",
  });
});

test("combineModuleNames falls back EN<->HI when only one override label is set and ignores whitespace", () => {
  const enOnlyYouth: CategoryModuleLite = {
    ...men,
    youth_name: "Cadets",
    youth_name_hi: "   ",
  };
  assert.deepEqual(combineModuleNames(singles, enOnlyYouth, u18), {
    name: "Cadets Under 18 Singles",
    nameHi: "Cadets 18 वर्ष से कम एकल",
  });

  const hiOnlyDoubles: CategoryModuleLite = {
    ...mix,
    doubles_name: "",
    doubles_name_hi: "संयुक्त",
  };
  assert.deepEqual(combineModuleNames(doubles, hiOnlyDoubles, openAge), {
    name: "संयुक्त Doubles",
    nameHi: "संयुक्त युगल",
  });

  const whitespaceOnly: CategoryModuleLite = {
    ...men,
    youth_name: "  ",
    youth_name_hi: "",
    doubles_name: " ",
    doubles_name_hi: "  ",
  };
  assert.deepEqual(combineModuleNames(doubles, whitespaceOnly, u18), {
    name: "Men Under 18 Doubles",
    nameHi: "पुरुष 18 वर्ष से कम युगल",
  });
});

test("combineModuleNames uses custom admin override labels and truncates to 120 chars", () => {
  const customGroup: CategoryModuleLite = {
    id: "gc",
    dimension: "GROUP",
    slug: "family",
    name: "Family",
    name_hi: "परिवार",
    entry_type: "",
    gender: "",
    age_min: null,
    age_max: null,
    is_default_neutral: false,
    youth_name: "Kids Family",
    youth_name_hi: "बच्चों का परिवार",
    doubles_name: "Family Pair",
    doubles_name_hi: "परिवार जोड़ी",
  };
  assert.deepEqual(combineModuleNames(singles, customGroup, u16), {
    name: "Kids Family Under 16 Singles",
    nameHi: "बच्चों का परिवार 16 वर्ष से कम एकल",
  });
  assert.deepEqual(combineModuleNames(doubles, customGroup, openAge), {
    name: "Family Pair Doubles",
    nameHi: "परिवार जोड़ी युगल",
  });

  const longGroup: CategoryModuleLite = {
    ...customGroup,
    name: "A".repeat(80),
    name_hi: "ब".repeat(80),
    youth_name: "",
    youth_name_hi: "",
    doubles_name: "",
    doubles_name_hi: "",
  };
  const longAge: CategoryModuleLite = {
    ...plus45,
    name: "B".repeat(60),
    name_hi: "स".repeat(60),
  };
  const longResult = combineModuleNames(singles, longGroup, longAge);
  assert.equal(longResult.name.length, 120);
  assert.equal(longResult.nameHi.length, 120);
});

test("buildModuleSignature sorts dimension keys canonically", () => {
  assert.equal(
    buildModuleSignature(doubles, men, openAge),
    "age:open|format:doubles|group:men",
  );
  assert.equal(buildModuleSignature(singles, null, u16), "age:under-16|format:singles");
});

test("generateCombinations creates cartesian preview with overrides and flags existing signatures", () => {
  const existing = new Set(["age:open|format:singles|group:men"]);
  const combos = generateCombinations({
    formats: [singles, doubles],
    groups: [men, mix],
    ageTiers: [openAge, u18],
    existingSignatures: existing,
  });
  assert.equal(combos.length, 8);
  assert.equal(combos.find((c) => c.name === "Men Singles")?.alreadyExists, true);
  assert.equal(combos.find((c) => c.name === "Boys Under 18 Singles")?.nameHi, "बालक 18 वर्ष से कम एकल");
  assert.equal(combos.find((c) => c.name === "Mixed Doubles")?.entryType, "DOUBLES");
  assert.equal(combos.find((c) => c.name === "Mixed Under 18 Doubles")?.nameHi, "मिश्रित 18 वर्ष से कम युगल");
});
