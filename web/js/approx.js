// A figure as the web's game texts say it (DECISIONS A129, E368): one rounded, human number with the word that keeps it
// true ("casi siete millones", "más de 21.000", "unos 37.000", "casi el 100 %"). The same rules as `rounded` and
// `rounded_pct` in pipeline/build/game_copy.py, which write the advisors' lines and the Novedades headlines;
// tests/test_web_copy.py holds the two to the same output. The browser needs its own copy because it writes the
// expedition cards from the lenses it already has.

const TOLERANCE = 0.05; // a round figure may be this far off, relative to the real one (game_copy.WEB_TOLERANCE)
const NEAR = 0.01; // within this, "unos" / "about" (game_copy.NEAR)
const ONE_DECIMAL_BELOW = 0.95; // below this, a figure keeps its first decimal; above, "1,0" is said "casi 1" (game_copy)

const WORDS = {
  es: { 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez",
        11: "once", 12: "doce", 15: "quince", 20: "veinte", 30: "treinta", 40: "cuarenta", 50: "cincuenta",
        60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa", 100: "cien", 1000: "mil" },
  en: { 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
        11: "eleven", 12: "twelve", 15: "fifteen", 20: "twenty", 30: "thirty", 40: "forty", 50: "fifty",
        60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety", 100: "a hundred", 1000: "a thousand" },
};
const APPROX = { es: ["casi ", "más de "], en: ["almost ", "over "] };
const NEAR_WORDS = { es: ["unos ", "unas "], en: ["about ", "about "] };
const PCT = {
  es: { "": "el {n} %", "casi ": "casi el {n} %", "más de ": "más del {n} %", "unos ": "cerca del {n} %" },
  en: { "": "{n}%", "almost ": "almost {n}%", "over ": "over {n}%", "about ": "about {n}%" },
};

const words = (lang) => WORDS[lang] || WORDS.en;

/** A number as game_copy's num() writes it: Spanish with a thousands point from five digits on and a decimal comma,
 *  English with a thousands comma. */
export function num(x, decimals = null, lang = "es") {
  const s = decimals == null ? String(Math.round(x)) : x.toFixed(decimals);
  const [whole, frac] = s.split(".");
  const neg = whole.startsWith("-"), digits = neg ? whole.slice(1) : whole;
  const group = (sep) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
  if (lang === "en") return (neg ? "-" : "") + group(",") + (frac ? `.${frac}` : "");
  return (neg ? "-" : "") + (digits.length <= 4 ? digits : group(".")) + (frac ? `,${frac}` : "");
}

/** x rounded as people say it: one significant digit, or two when one is more than `tolerance` off; whole numbers. */
export function about(x, tolerance = TOLERANCE) {
  if (!(x > 0)) throw new RangeError(`about(${x}): only positive figures`);
  let v = 0;
  for (const digits of [1, 2]) {
    const step = Math.max(1, 10 ** (Math.floor(Math.log10(x)) - digits + 1));
    v = Math.round(Math.round(x / step) * step);
    if (Math.abs(v - x) <= tolerance * x) return v;
  }
  return v;
}

/** A round number in words when it has them ("treinta", "nueve millones", "seis millones y medio"), else in digits. */
export function numberWords(n, lang = "es") {
  const w = words(lang);
  if (w[n]) return w[n];
  const m = Math.floor(n / 1e6);
  if (n >= 1e6 && n % 1e6 === 5e5 && (m === 1 || w[m])) {
    if (lang === "es") return m === 1 ? "un millón y medio" : `${w[m]} millones y medio`;
    return m === 1 ? "one and a half million" : `${w[m]} and a half million`;
  }
  if (n >= 1e6 && n % 1e6 === 0) {
    if (lang === "es") return m === 1 ? "un millón" : `${w[m] || num(m, null, lang)} millones`;
    return `${m === 1 ? "a" : w[m] || num(m, null, lang)} million`;
  }
  const k = n / 1000;
  if (n > 1000 && n < 1e6 && n % 1000 === 0 && w[k] && k < 100) return lang === "es" ? `${w[k]} mil` : `${w[k]} thousand`;
  return num(n, null, lang);
}

/** The word that keeps a round figure v true of x: none when exact, "unos"/"unas"/"about" within NEAR, else
 *  "casi"/"almost" (v above x) or "más de"/"over" (v below). */
export function word(v, x, lang, feminine = false) {
  if (v === x) return "";
  if (Math.abs(v - x) <= NEAR * x) return (NEAR_WORDS[lang] || NEAR_WORDS.en)[feminine ? 1 : 0];
  return (APPROX[lang] || APPROX.en)[v < x ? 1 : 0];
}

/** A figure rounded with its word: "casi 33.000", "unos 37.000", "unas 340.000" (`feminine`), "over 140". Below one,
 *  with its first decimal (up to ONE_DECIMAL_BELOW). */
export function approx(x, lang = "es", { feminine = false } = {}) {
  if (x > 0 && x < ONE_DECIMAL_BELOW) return num(Math.round(x * 10) / 10, 1, lang);
  const v = about(x), words = numberWords(v, lang);
  const millions = /(millón|millones|y medio)$/.test(words); // masculine in Spanish: «unos 560 millones de personas»
  return word(v, x, lang, feminine && !millions) + words;
}

/** A share (0.234) as a percentage with its word: "más del 23 %", "casi el 100 %", "cerca del 53 %", "el 15 %"; in
 *  English "over 23%", "about 53%". Below one per cent, with its first decimal. */
export function approxPct(share, lang = "es") {
  const x = 100 * share, table = PCT[lang] || PCT.en;
  if (x > 0 && x < ONE_DECIMAL_BELOW) return table[""].replace("{n}", num(Math.round(x * 10) / 10, 1, lang));
  const v = about(x);
  return table[word(v, x, lang)].replace("{n}", num(v, null, lang));
}

/** Spanish puts «de» between «millón»/«millones» and the noun it counts: «más de cinco millones de visitantes»
 *  (game_copy.de_millions). */
export const deMillions = (text) => text.replace(/\b(millón y medio|millones y medio|millón|millones) (?!de\b|y\b)(?=[a-záéíóúñ])/g, "$1 de ");
