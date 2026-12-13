import type { Theme } from "@/types/api";

const STORAGE_KEY = "luno-theme";

export function applyTheme(theme: Theme) {
  document.documentElement.classList.toggle("dark", theme === "DARK");
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {}
}

export function applyStoredTheme() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "DARK" || stored === "LIGHT") applyTheme(stored);
  } catch {}
}
