"use client";
import Flow from "./landing/Flow";

import { Button } from "@/components/ui/button";
import Brand from "./Brand";
import {
  Menu,
  Moon,
  Sun,
  X,
  PanelsTopLeft,
  ChartNoAxesColumn,
  ArrowLeftRight,
  FileInput,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const destinations = [
  ["/workspace", "Workspace", PanelsTopLeft],
  ["/benchmarks", "Benchmarks", ChartNoAxesColumn],
  ["/convert", "Convert", ArrowLeftRight],
  ["/ingest", "Import", FileInput],
] as const;

type Theme = "light" | "dark";

function getInitialTheme(): Theme {
  if (typeof window === "undefined") return "light";

  const stored = localStorage.getItem("theme");
  if (stored === "light" || stored === "dark") return stored;

  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

export function Navbar() {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const [theme, setTheme] = useState<Theme>(getInitialTheme);

  useEffect(() => {
    localStorage.setItem("theme", theme);
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  if (pathname === "/") return null;

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
  };

  return (
    <>
      <div className="app-flow">
        <Flow />
      </div>
      <header
        className="app-header"
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
        }}
      >
        <div>
          <Brand />
          <nav id="tools" aria-label="Tools" data-open={open}>
            {destinations.map(([href, name, Icon]) => (
              <Link
                key={href}
                href={href}
                onClick={() => setOpen(false)}
                aria-current={pathname === href ? "page" : undefined}
              >
                <Icon size={17} />
                {name}
              </Link>
            ))}
          </nav>
          <Button
            variant="outline"
            size="icon-lg"
            aria-label="Toggle theme"
            onClick={toggleTheme}
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </Button>
          <Button
            variant="outline"
            className="md:hidden"
            size="icon-lg"
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            aria-controls="tools"
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <Menu />}
          </Button>
        </div>
      </header>
    </>
  );
}
