import { useEffect, useRef, useState } from "react";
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
  avatarUrl?: string;
  unread: number;
  onNavigate: (route: NavTab) => void;
  onSettings: (section: "general" | "account") => void;
  onHelp: () => void;
  onStop: () => void;
}

export function Sidebar({ tab, name, avatarUrl, unread, onNavigate, onSettings, onHelp, onStop }: SidebarProps) {
  const [profileOpen, setProfileOpen] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const [pinned, setPinned] = useState(() => localStorage.getItem("monday.sidebar.pinned") === "true");
  const hoverTimer = useRef<number>();
  const asideRef = useRef<HTMLElement>(null);
  const pinnedRef = useRef(pinned);
  pinnedRef.current = pinned;
  const expanded = pinned || hovered || keyboardOpen || profileOpen;

  function scheduleHover(open: boolean) {
    window.clearTimeout(hoverTimer.current);
    hoverTimer.current = window.setTimeout(() => setHovered(open), open ? 150 : 400);
  }

  function collapseTransient() {
    window.clearTimeout(hoverTimer.current);
    setHovered(false);
    setKeyboardOpen(false);
    setProfileOpen(false);
  }

  function togglePinned() {
    window.clearTimeout(hoverTimer.current);
    setPinned((prev) => {
      const next = !prev;
      localStorage.setItem("monday.sidebar.pinned", String(next));
      if (!next) {
        setHovered(false);
        setKeyboardOpen(false);
      }
      return next;
    });
  }

  useEffect(() => {
    function toggle(event: KeyboardEvent) {
      if (event.key === "Escape") {
        collapseTransient();
        return;
      }
      if (!event.ctrlKey || event.altKey || event.shiftKey || event.key.toLowerCase() !== "b" || event.repeat) return;
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, [contenteditable]")) return;
      event.preventDefault();
      togglePinned();
    }
    function handleWindowBlur() {
      collapseTransient();
    }
    function handleDocumentLeave() {
      if (!pinnedRef.current) scheduleHover(false);
    }
    function handlePointerMove(event: MouseEvent) {
      if (pinnedRef.current) return;
      const el = asideRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      if (event.clientX > rect.right + 4) {
        setHovered((wasHovered) => {
          if (wasHovered) scheduleHover(false);
          return wasHovered;
        });
      }
    }
    window.addEventListener("keydown", toggle);
    window.addEventListener("blur", handleWindowBlur);
    document.addEventListener("mouseleave", handleDocumentLeave);
    window.addEventListener("mousemove", handlePointerMove, { passive: true });
    return () => {
      window.removeEventListener("keydown", toggle);
      window.removeEventListener("blur", handleWindowBlur);
      document.removeEventListener("mouseleave", handleDocumentLeave);
      window.removeEventListener("mousemove", handlePointerMove);
      window.clearTimeout(hoverTimer.current);
    };
  }, []);
  const [avatarFailed, setAvatarFailed] = useState(false);
  useEffect(() => { setAvatarFailed(false); }, [avatarUrl]);
  const initials = name.trim().split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  function select(action: () => void) {
    setProfileOpen(false);
    if (!pinned) {
      setKeyboardOpen(false);
      setHovered(false);
    }
    action();
  }
  return (
    <aside ref={asideRef} className="sidebar" data-expanded={expanded} data-pinned={pinned}
      onPointerEnter={() => { if (!pinned) scheduleHover(true); }}
      onPointerLeave={() => { if (!pinned) scheduleHover(false); }}>
      <div className="brand-header">
        {expanded && <span className="brand-text brand-title"><span className="brand-mark" aria-hidden /> MONDAY</span>}
        <button className="nav-btn sidebar-collapse" aria-label={pinned ? "Unpin sidebar" : "Pin sidebar"} title={pinned ? "Unpin sidebar (Ctrl+B)" : "Pin sidebar (Ctrl+B)"}
          aria-expanded={expanded} aria-pressed={pinned} onClick={togglePinned}>
          <Menu size={17} />
        </button>
      </div>
      <nav aria-label="Workspace" className="sidebar-nav">
        {groups.map((group, index) => (
          <div className="sidebar-group" key={group[0].id} data-group={index}>
            {group.map(({ id, name: label, icon: Icon }) => (
              <button key={id} className={`nav-btn ${tab === id ? "active" : ""}`}
                aria-current={tab === id ? "page" : undefined} title={label} onClick={() => select(() => onNavigate(id))}>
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
          {avatarUrl && !avatarFailed ? (
            <img
              src={avatarUrl}
              alt=""
              width={26}
              height={26}
              className="profile-avatar"
              style={{ objectFit: "cover" }}
              onError={() => setAvatarFailed(true)}
            />
          ) : (
            <span className="profile-avatar" aria-hidden>{initials || "M"}</span>
          )}
          <span className="nav-label profile-name" title={name}>{name}</span>
          <ChevronDown size={14} className="nav-label profile-chevron" />
        </button>
      </div>
    </aside>
  );
}
