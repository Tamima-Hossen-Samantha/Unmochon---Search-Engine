// The public website (scripts/public_site.py): language and dark mode. The app itself uses app.js.
(function () {
  "use strict";
  const html = document.documentElement, link = document.getElementById("lang-toggle-link"), theme = document.createElement("button");
  let language = "bn"; try { if (localStorage.getItem("unmochon-language") === "en") language = "en"; } catch (_) { /* Bangla */ }
  function show() {
    html.lang = language; link.textContent = language === "bn" ? "English" : "বাংলা"; document.title = language === "bn" ? "উন্মোচন" : "Unmochon";
    document.querySelectorAll("[data-bn][data-en]").forEach(e => { e.textContent = e.dataset[language]; });
    const dark = unmochonTheme.isDark(); theme.title = language === "bn" ? (dark ? "হালকা মোড" : "গাঢ় মোড") : (dark ? "Light mode" : "Dark mode"); theme.setAttribute("aria-label", theme.title);
    theme.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${dark
      ? '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>'
      : '<path d="M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2z"/>'}</svg>`;
  }
  theme.type = "button"; theme.className = "theme-switch"; theme.addEventListener("click", unmochonTheme.toggle); addEventListener("unmochon-theme", show);
  link.after(theme);
  link.addEventListener("click", event => {
    event.preventDefault(); language = language === "bn" ? "en" : "bn"; try { localStorage.setItem("unmochon-language", language); } catch (_) { /* only now */ }
    show();
  });
  show();
}());
