// The language switch of a country published in several languages (page settings `langs`, app/country.js): a small
// button at the end of the top bar per other language, and the language in the shareable URL (#lang=en), so a link
// opens in the sender's language. Picking one reloads the page in it. A country in one language (the US) gets none.
import { country, pickLang, putLang, switchLang } from "../../app/country.js";

// Each button is written in the language it switches to, so a reader of that language finds it.
const OFFER = { en: "Read in English", es: "Ver en español" };

export function install(app) {
  const c = country();
  const others = Object.keys(c.langs || {}).filter((l) => l !== c.lang);
  if (!others.length) return;
  // A link's language is shown (switchLang does nothing when it is already). Back to an entry the site wrote before
  // a switch brings its old #lang=: the language picked since stays (pickLang) and the entry takes it, in place, so
  // the next hash write does not push another entry and lose Forward.
  app.hash.register("lang", {
    get: () => country().lang,
    set(v) {
      if (!v) return;
      if (v === pickLang(c.langs)) switchLang(v);
      else putLang(country().lang);
    },
  });
  app.hash.soon?.();
  const host = document.querySelector("#topbar .tb-buttons");
  for (const lang of others) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-icon btn-lang";
    b.lang = lang;
    b.title = OFFER[lang] ?? lang;
    // The code on the bar; the whole offer too in the phone's «Más» menu (ui/topbarMenu.js), where buttons have names.
    b.innerHTML = `${lang.toUpperCase()}<span class="lbl lbl-menu"> · ${b.title}</span>`;
    b.setAttribute("aria-label", b.title);
    b.addEventListener("click", () => switchLang(lang));
    host?.appendChild(b);
  }
}
