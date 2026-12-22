// Shared look, version 2. Written by a script from one source. Do not change it here.
// The theme of this page. Put it into the head, before anything is drawn. It gives the first element data-theme (light or
// dark), data-mode, and data-side="dark" when the side panel is dark on a light page. look.css does the rest: the app gives
// its side panel the class look-side.
//
//   look.wear(mode)     shows a choice: "auto" (as the computer), "light", "split" (light with a dark side panel) or "dark"
//   look.follow(read)   calls read() each time the window comes to the front, and wears the mode that it gives.
//                       read can be async. Anything else than a mode, such as null, changes nothing.
//   look.mode           the mode that the page wears now, and look.theme the theme that follows from it
//   "look"              the event of the document after another theme or side panel is on, for graphs that hold colours themselves
const look = (() => {
  const modes = ["auto", "light", "split", "dark"];
  const root = document.documentElement;
  const dark = matchMedia("(prefers-color-scheme: dark)");
  let mode = "auto";
  let chosen = 0; // Counts what was worn, so that an answer from before the last choice is too old.

  function show() {
    const theme = mode === "auto" ? (dark.matches ? "dark" : "light") : mode === "split" ? "light" : mode;
    const side = mode === "split" ? "dark" : theme;
    const isNews = theme !== root.dataset.theme || (mode === "split") !== (root.dataset.side === "dark");
    root.dataset.mode = mode;
    root.dataset.theme = theme;
    if (mode === "split") root.dataset.side = side;
    else delete root.dataset.side;
    if (isNews) document.dispatchEvent(new CustomEvent("look", { detail: { theme, side } }));
  }

  function wear(wanted) {
    chosen += 1;
    mode = modes.includes(wanted) ? wanted : "auto";
    show();
  }

  function follow(read) {
    let last = 0;
    const ask = async () => {
      if (document.visibilityState === "hidden") return;
      const mine = ++last;
      const before = chosen;
      const wanted = await Promise.resolve().then(read).catch(() => null);
      // An answer is too old when a newer question is on its way, or when the reader chose something meanwhile.
      if (modes.includes(wanted) && mine === last && before === chosen) wear(wanted);
    };
    addEventListener("focus", ask);
    document.addEventListener("visibilitychange", ask);
    addEventListener("pageshow", (event) => event.persisted && ask());
  }

  dark.addEventListener("change", show);
  return { wear, follow, get mode() { return mode; }, get theme() { return root.dataset.theme; } };
})();
