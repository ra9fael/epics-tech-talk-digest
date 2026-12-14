// Keyboard shortcuts: / search, j/k move between threads, u/d page
// up/down, gg/G first/last, m/o fold/unfold all day groups, Enter
// read, b theme, 1-7 language, Esc back. A single g is reported as
// g-pending; the app turns two quick g presses into gg. Never fire while typing in a field
// (Escape excepted) or with Ctrl/Meta/Alt held, so browser and IME
// shortcuts keep working.
export type ShortcutAction =
  | { type: "focus-search" }
  | { type: "next" }
  | { type: "prev" }
  | { type: "read" }
  | { type: "theme" }
  | { type: "page-up" }
  | { type: "page-down" }
  | { type: "fold-all" }
  | { type: "unfold-all" }
  | { type: "last" }
  | { type: "g-pending" }
  | { type: "lang"; index: number }
  | { type: "escape" };

export function isTypingTarget(el: EventTarget | null): boolean {
  const node = el as HTMLElement | null;
  if (!node || typeof node.tagName !== "string") return false;
  return (
    node.tagName === "INPUT" ||
    node.tagName === "TEXTAREA" ||
    node.tagName === "SELECT" ||
    node.isContentEditable === true
  );
}

export function shortcutAction(e: {
  key: string;
  ctrlKey?: boolean;
  metaKey?: boolean;
  altKey?: boolean;
  target?: EventTarget | null;
}): ShortcutAction | null {
  if (e.key === "Escape") return { type: "escape" };
  if (e.ctrlKey || e.metaKey || e.altKey) return null;
  if (isTypingTarget(e.target ?? null)) return null;
  switch (e.key) {
    case "/":
      return { type: "focus-search" };
    case "j":
      return { type: "next" };
    case "k":
      return { type: "prev" };
    case "Enter": {
      // Let focused buttons/links keep their native Enter behaviour.
      const tag = (e.target as HTMLElement | null)?.tagName;
      return tag === "BUTTON" || tag === "A" ? null : { type: "read" };
    }
    case "b":
      return { type: "theme" };
    case "u":
      return { type: "page-up" };
    case "d":
      return { type: "page-down" };
    case "m":
      return { type: "fold-all" };
    case "o":
      return { type: "unfold-all" };
    case "G":
      return { type: "last" };
    case "g":
      return { type: "g-pending" };
    default:
      if (/^[1-7]$/.test(e.key)) return { type: "lang", index: Number(e.key) - 1 };
      return null;
  }
}
