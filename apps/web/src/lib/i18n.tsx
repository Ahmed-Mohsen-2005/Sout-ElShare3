"use client";
import { createContext, useContext, useEffect, useState } from "react";

export type Lang = "en" | "ar";

export const NAV = [
  { href: "/", en: "Overview", ar: "نظرة عامة", icon: "LayoutDashboard" },
  { href: "/studio/", en: "Research Studio", ar: "استوديو البحث", icon: "PenLine" },
  { href: "/population/", en: "Population Explorer", ar: "مستكشف السكان", icon: "Users" },
  { href: "/live/", en: "Live Run", ar: "تشغيل مباشر", icon: "Zap" },
  { href: "/simulation/", en: "Simulation Lab", ar: "معمل المحاكاة", icon: "Radio" },
  { href: "/network/", en: "Social Network Explorer", ar: "الشبكة الاجتماعية", icon: "Share2" },
  { href: "/scenarios/", en: "Scenario Lab", ar: "معمل السيناريوهات", icon: "GitCompare" },
  { href: "/creative/", en: "Creative Studio", ar: "استوديو الإعلانات", icon: "Image" },
  { href: "/business/", en: "Business Intelligence", ar: "ذكاء الأعمال", icon: "BarChart3" },
  { href: "/council/", en: "Decision Review", ar: "مراجعة القرار", icon: "Scale" },
  { href: "/trust/", en: "Trust & Validation", ar: "الثقة والتحقق", icon: "ShieldCheck" },
  { href: "/reports/", en: "Decision Reports", ar: "تقارير القرار", icon: "FileText" },
  { href: "/settings/", en: "Workspace Settings", ar: "إعدادات مساحة العمل", icon: "Settings" },
] as const;

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: "en", setLang: () => {} });

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLang] = useState<Lang>("en");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    // Read the saved choice before anything writes it back (writing "en" first lost the Arabic setting on reload).
    const saved = localStorage.getItem("ses-lang");
    if (saved === "ar" || saved === "en") setLang(saved);
    setReady(true);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    if (ready) localStorage.setItem("ses-lang", lang);
  }, [lang, ready]);
  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
}

export const useLang = () => useContext(Ctx);
export const t = (lang: Lang, en: string, ar: string) => (lang === "ar" ? ar : en);
