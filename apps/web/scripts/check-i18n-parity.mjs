import fs from "node:fs";
import path from "node:path";

const messagesDir = path.resolve(import.meta.dirname, "../messages");
const en = JSON.parse(fs.readFileSync(path.join(messagesDir, "en.json"), "utf8"));
const hi = JSON.parse(fs.readFileSync(path.join(messagesDir, "hi.json"), "utf8"));

function collectKeys(obj, prefix = "") {
  const keys = [];
  for (const [k, v] of Object.entries(obj)) {
    const full = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      keys.push(...collectKeys(v, full));
    } else {
      keys.push(full);
    }
  }
  return keys.sort();
}

const enKeys = collectKeys(en);
const hiKeys = collectKeys(hi);

const missingInHi = enKeys.filter((k) => !hiKeys.includes(k));
const extraInHi = hiKeys.filter((k) => !enKeys.includes(k));

if (missingInHi.length > 0 || extraInHi.length > 0) {
  console.error("i18n parity check failed!");
  if (missingInHi.length) console.error("Missing in hi.json:", missingInHi);
  if (extraInHi.length) console.error("Extra in hi.json:", extraInHi);
  process.exit(1);
}

console.log(`i18n parity OK: ${enKeys.length} keys match identically between en.json and hi.json.`);
