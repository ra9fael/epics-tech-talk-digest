// Theme: system default, manual override remembered locally.
export type ThemeChoice = "light" | "dark" | null;

export function currentChoice(): ThemeChoice {
  const saved = localStorage.getItem("epics-theme");
  return saved === "light" || saved === "dark" ? saved : null;
}

export function applyTheme(): ThemeChoice {
  const saved = currentChoice();
  const dark = saved
    ? saved === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  return saved;
}

export function cycleTheme(): ThemeChoice {
  const cur = currentChoice();
  const next: ThemeChoice = !cur ? "light" : cur === "light" ? "dark" : null;
  if (next) localStorage.setItem("epics-theme", next);
  else localStorage.removeItem("epics-theme");
  return applyTheme();
}
