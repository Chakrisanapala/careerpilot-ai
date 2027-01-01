import React, { createContext, useContext, useEffect, useState } from "react";

export type ThemeMode = "light" | "dark" | "system";
type ResolvedTheme = "light" | "dark";

interface ThemeCtx {
  theme: ResolvedTheme;
  themeMode: ThemeMode;
  setThemeMode: (mode: ThemeMode) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeCtx>({
  theme: "light",
  themeMode: "light",
  setThemeMode: () => {},
  toggleTheme: () => {},
});

function resolveTheme(mode: ThemeMode): ResolvedTheme {
  if (mode === "system") {
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  return mode;
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Default light theme is Soft Pink & White per design specification
  const [themeMode, setThemeModeState] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem("careerpilot_theme_mode");
    if (saved === "light" || saved === "dark" || saved === "system") return saved;
    return "light";
  });

  const [theme, setTheme] = useState<ResolvedTheme>(() => resolveTheme(themeMode));

  useEffect(() => {
    const apply = () => {
      const next = resolveTheme(themeMode);
      setTheme(next);
      document.documentElement.classList.toggle("dark", next === "dark");
    };
    apply();
    localStorage.setItem("careerpilot_theme_mode", themeMode);

    if (themeMode === "system" && window.matchMedia) {
      const mq = window.matchMedia("(prefers-color-scheme: dark)");
      const handler = () => apply();
      mq.addEventListener("change", handler);
      return () => mq.removeEventListener("change", handler);
    }
  }, [themeMode]);

  const setThemeMode = (mode: ThemeMode) => setThemeModeState(mode);
  const toggleTheme = () => setThemeModeState((prev) => (resolveTheme(prev) === "light" ? "dark" : "light"));

  return (
    <ThemeContext.Provider value={{ theme, themeMode, setThemeMode, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => useContext(ThemeContext);
