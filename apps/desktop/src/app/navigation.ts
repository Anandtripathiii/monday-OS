import { useEffect, useState } from "react";

const routes = ["home", "insights", "history", "dictation", "agent", "apps", "dashboard",
  "calendar", "tasks", "expenses", "notifications", "notes", "settings", "design"] as const;

export type NavTab = typeof routes[number];

function readRoute(): NavTab {
  const hash = window.location.hash.slice(2);
  return routes.find((route) => route === hash) || "home";
}

export function useHashNavigation() {
  const [tab, setTab] = useState(readRoute);
  useEffect(() => {
    const sync = () => setTab(readRoute());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function navigate(route: NavTab) {
    window.location.hash = `/${route}`;
    setTab(route);
  }
  return [tab, navigate] as const;
}
