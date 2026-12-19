import { useState } from "react";
import { Activity, AlertOctagon, Bell, Bot, Boxes, Calendar, CheckSquare, ChevronDown,
  History, Home, Menu, Settings, StickyNote, Wallet, Wand2 } from "lucide-react";
import type { NavTab } from "../app/navigation";

const groups = [
  [{ id: "home", name: "Dashboard", icon: Home }, { id: "insights", name: "Insights", icon: Activity },
    { id: "history", name: "History", icon: History }, { id: "dictation", name: "Dictation", icon: Wand2 },
    { id: "agent", name: "Agent", icon: Bot }, { id: "apps", name: "Apps", icon: Boxes }],
  [{ id: "calendar", name: "Calendar", icon: Calendar }, { id: "tasks", name: "Tasks", icon: CheckSquare },
    { id: "expenses", name: "Expenses", icon: Wallet }, { id: "notifications", name: "Notifications", icon: Bell },
    { id: "notes", name: "Notes & Files", icon: StickyNote }],
] as const;

interface SidebarProps {
  tab: NavTab;
  name: string;
  unread: number;
  onNavigate: (route: NavTab) => void;
  onCollapse: () => void;
  onSettings: (section: "general" | "account") => void;
  onHelp: () => void;
  onStop: () => void;
}

export function Sidebar({ tab, name, unread, onNavigate, onCollapse, onSettings, onHelp, onStop }: SidebarProps) {
  const [profileOpen, setProfileOpen] = useState(false);
  const initials = name.trim().split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  function select(action: () => void) {
    setProfileOpen(false);
    action();
  }
  return (
    <aside className="sidebar">
      <div className="brand-header">
        <span className="brand-text brand-title"><span className="brand-mark" aria-hidden /> MONDAY</span>
        <button className="btn sidebar-collapse" aria-label="Toggle Sidebar" title="Toggle Sidebar" onClick={onCollapse}>
          <Menu size={16} />
        </button>
      </div>
      <nav aria-label="Workspace" className="sidebar-nav">
        {groups.map((group, index) => (
          <div className="sidebar-group" key={group[0].id} data-group={index}>
            {group.map(({ id, name: label, icon: Icon }) => (
              <button key={id} className={`nav-btn ${tab === id ? "active" : ""}`}
                aria-current={tab === id ? "page" : undefined} title={label} onClick={() => onNavigate(id)}>
                <Icon size={17} />
                <span className="nav-label">{label}</span>
                {id === "notifications" && unread > 0 && <span className="sidebar-count">{unread}</span>}
              </button>
            ))}
          </div>
        ))}
      </nav>
      <div className="sidebar-footer" onKeyDown={(event) => {
        if (event.key === "Escape") setProfileOpen(false);
      }}>
        {profileOpen && (
          <div className="profile-actions" aria-label="Profile actions">
            <button className="nav-btn" onClick={() => select(() => onSettings("general"))}><Settings size={16} /> Settings</button>
            <button className="nav-btn" onClick={() => select(onHelp)}>Help</button>
            <button className="nav-btn" onClick={() => select(() => onSettings("account"))}>Account & sign out</button>
            <button className="nav-btn" onClick={() => select(onStop)}><AlertOctagon size={16} /> Emergency stop</button>
          </div>
        )}
        <button className="nav-btn profile-trigger" aria-expanded={profileOpen} aria-label="Profile" title="Profile"
          onClick={() => setProfileOpen((value) => !value)}>
          <span className="profile-avatar" aria-hidden>{initials || "M"}</span>
          <span className="nav-label profile-name" title={name}>{name}</span>
          <ChevronDown size={14} className="nav-label profile-chevron" />
        </button>
      </div>
    </aside>
  );
}
