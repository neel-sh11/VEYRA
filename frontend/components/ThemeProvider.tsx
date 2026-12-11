"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { AccentTone, ChatPreferences, ThemeMode } from "@/types";

interface ThemeContextValue {
  theme: ThemeMode;
  resolvedTheme: "light" | "dark";
  accent: AccentTone;
  prefs: ChatPreferences;
  setTheme: (theme: ThemeMode) => void;
  setAccent: (accent: AccentTone) => void;
  updatePrefs: (patch: Partial<ChatPreferences>) => void;
}

const DEFAULT_PREFS: ChatPreferences = {
  density: "comfortable",
  showTimestamps: true,
  enterToSend: true,
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>("light");
  const [resolvedTheme, setResolvedTheme] = useState<"light" | "dark">("light");
  const [accent, setAccentState] = useState<AccentTone>("terracotta");
  const [prefs, setPrefs] = useState<ChatPreferences>(DEFAULT_PREFS);

  useEffect(() => {
    try {
      const savedTheme = localStorage.getItem("persona.theme") as ThemeMode | null;
      const savedAccent = localStorage.getItem("persona.accent") as AccentTone | null;
      const savedPrefs = localStorage.getItem("persona.prefs");
      if (savedTheme === "light" || savedTheme === "dark" || savedTheme === "system") {
        setThemeState(savedTheme);
      }
      if (savedAccent === "terracotta" || savedAccent === "amber") {
        setAccentState(savedAccent);
      }
      if (savedPrefs) {
        setPrefs({ ...DEFAULT_PREFS, ...(JSON.parse(savedPrefs) as Partial<ChatPreferences>) });
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const active = theme === "system" ? (media.matches ? "dark" : "light") : theme;
      setResolvedTheme(active);
      document.documentElement.setAttribute("data-theme", active);
      document.documentElement.setAttribute("data-accent", accent);
    };
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme, accent]);

  const setTheme = useCallback((next: ThemeMode) => {
    setThemeState(next);
    try {
      localStorage.setItem("persona.theme", next);
    } catch {
      // ignore
    }
  }, []);

  const setAccent = useCallback((next: AccentTone) => {
    setAccentState(next);
    try {
      localStorage.setItem("persona.accent", next);
    } catch {
      // ignore
    }
  }, []);

  const updatePrefs = useCallback((patch: Partial<ChatPreferences>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...patch };
      try {
        localStorage.setItem("persona.prefs", JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  return (
    <ThemeContext.Provider
      value={{ theme, resolvedTheme, accent, prefs, setTheme, setAccent, updatePrefs }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
