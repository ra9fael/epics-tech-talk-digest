// Theme: light by default, toggle switches light <-> dark only.
// The choice is remembered locally; no system-following third state.
export type ThemeChoice = "light" | "dark";

export function currentChoice(): ThemeChoice {
  return localStorage.getItem("epics-theme") === "dark" ? "dark" : "light";
}

export function applyTheme(): ThemeChoice {
  const choice = currentChoice();
  document.documentElement.dataset.theme = choice;
  return choice;
}

export function cycleTheme(): ThemeChoice {
  const next: ThemeChoice = currentChoice() === "light" ? "dark" : "light";
  localStorage.setItem("epics-theme", next);
  return applyTheme();
}
