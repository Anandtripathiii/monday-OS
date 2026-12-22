import React, { useState } from "react";
import { Check, Moon, Play, Plus, Search, Settings, Sun, Trash2 } from "lucide-react";
import { AnimatedHeading } from "../components/GlassUI";
import {
  Button,
  Checkbox,
  IconButton,
  Input,
  KeyChipUI,
  SegmentedControl,
  StatusBadge,
  Switch,
  TextLink,
} from "../components/ui/Controls";

const TOKEN_SWATCHES = [
  { name: "--bg-window", label: "Window" },
  { name: "--bg-sidebar", label: "Sidebar" },
  { name: "--bg-surface", label: "Surface" },
  { name: "--bg-raised", label: "Raised" },
  { name: "--accent", label: "Accent" },
  { name: "--accent-hover", label: "Hover" },
  { name: "--accent-press", label: "Press" },
  { name: "--text", label: "Ink" },
  { name: "--text-muted", label: "Muted" },
  { name: "--danger", label: "Danger" },
  { name: "--success", label: "Success" },
  { name: "--notch", label: "Notch" },
] as const;

export const DesignStorybook: React.FC<{
  currentTheme: string;
  onChangeTheme: (theme: "dark" | "light" | "auto") => void;
}> = ({ currentTheme, onChangeTheme }) => {
  const [segment, setSegment] = useState<"all" | "dark" | "light">("all");
  const [switchOn, setSwitchOn] = useState(true);
  const [switchOff, setSwitchOff] = useState(false);
  const [checkedA, setCheckedA] = useState(true);
  const [checkedB, setCheckedB] = useState(false);
  const [radioVal, setRadioVal] = useState<"coral" | "high">("coral");
  const [sampleInput, setSampleInput] = useState("Open YouTube and play lofi");

  const themeMode: "dark" | "light" | "auto" =
    currentTheme === "light" ? "light" : currentTheme === "auto" ? "auto" : "dark";

  return (
    <div data-page="design" data-design-storybook="true" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <AnimatedHeading
        title="Coral Black & Coral Red Design System"
        subtitle="Unified primitives, button matrix, states, typography, and accessible token surfaces."
        right={
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <SegmentedControl
              ariaLabel="Theme Preview Mode"
              value={themeMode}
              onChange={(v) => onChangeTheme(v)}
              options={[
                { id: "dark", label: "Dark" },
                { id: "light", label: "Light" },
                { id: "auto", label: "Auto" },
              ]}
            />
          </div>
        }
      />

      {/* Token Swatches */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <strong style={{ fontSize: 14 }}>Color Tokens (Active Mode: {themeMode})</strong>
          <div style={{ display: "flex", gap: 6 }}>
            <StatusBadge tone="reconnect">Attention</StatusBadge>
            <StatusBadge tone="connected">Connected</StatusBadge>
            <StatusBadge tone="danger">Alert</StatusBadge>
            <StatusBadge tone="neutral">Idle</StatusBadge>
          </div>
        </div>
        <div className="grid-3">
          {TOKEN_SWATCHES.map((sw) => (
            <div key={sw.name} className="sub-tile" style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: 8,
                  background: `var(${sw.name})`,
                  border: "1px solid var(--border-strong)",
                  flexShrink: 0,
                }}
              />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 12.5, fontWeight: 600 }}>{sw.label}</div>
                <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>{sw.name}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Complete Button Variants x Sizes Matrix */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <strong style={{ fontSize: 14 }}>Button Matrix — Variants, Sizes & States</strong>
        <div style={{ display: "grid", gap: 10 }}>
          {(["primary", "secondary", "tonal", "ghost", "destructive"] as const).map((variant) => (
            <div
              key={variant}
              className="sub-tile"
              data-variant-row={variant}
              style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}
            >
              <span className="mono" style={{ width: 96, fontSize: 12, color: "var(--text-muted)" }}>{variant}</span>
              <Button variant={variant} size="sm" leftIcon={<Play size={14} />}>Small</Button>
              <Button variant={variant} size="md" leftIcon={<Check size={16} />}>Default</Button>
              <Button variant={variant} size="lg" leftIcon={<Plus size={18} />}>Large</Button>
              <Button variant={variant} size="md" loading>Loading</Button>
              <Button variant={variant} size="md" disabled>Disabled</Button>
              {variant === "destructive" && (
                <Button variant="destructive" filledDanger size="md" leftIcon={<Trash2 size={16} />}>Filled Danger</Button>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Controls Row: IconButtons, SegmentedControl, Switches, Checkboxes, Radios, Inputs */}
      <div className="grid-2">
        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <strong style={{ fontSize: 14 }}>Interactive Controls</strong>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <IconButton label="Dark mode" onClick={() => onChangeTheme("dark")}>
              <Moon size={16} />
            </IconButton>
            <IconButton label="Light mode" onClick={() => onChangeTheme("light")}>
              <Sun size={16} />
            </IconButton>
            <IconButton label="Settings preview">
              <Settings size={16} />
            </IconButton>
            <SegmentedControl
              ariaLabel="Filter controls"
              value={segment}
              onChange={setSegment}
              options={[
                { id: "all", label: "All" },
                { id: "dark", label: "Compact" },
                { id: "light", label: "Expanded" },
              ]}
            />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Switch checked={switchOn} onChange={setSwitchOn} label="Active Switch" />
              <span style={{ fontSize: 13 }}>Enabled</span>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Switch checked={switchOff} onChange={setSwitchOff} label="Inactive Switch" />
              <span style={{ fontSize: 13, color: "var(--text-muted)" }}>Off</span>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Switch checked={false} onChange={() => {}} disabled label="Disabled Switch" />
              <span style={{ fontSize: 13, color: "var(--text-muted)" }}>Disabled</span>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
            <Checkbox checked={checkedA} onChange={setCheckedA} label="Auto-confirm safe tasks" />
            <Checkbox checked={checkedB} onChange={setCheckedB} label="Verbose status" />
            <Checkbox radio checked={radioVal === "coral"} onChange={() => setRadioVal("coral")} label="Coral accent" />
            <Checkbox radio checked={radioVal === "high"} onChange={() => setRadioVal("high")} label="High focus" />
          </div>
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <strong style={{ fontSize: 14 }}>Inputs, Chips & Typography</strong>
          <div style={{ position: "relative" }}>
            <Input
              value={sampleInput}
              onChange={(e) => setSampleInput(e.target.value)}
              placeholder="Type a command..."
              aria-label="Sample text input"
            />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <KeyChipUI>Ctrl</KeyChipUI>
            <KeyChipUI>Alt</KeyChipUI>
            <KeyChipUI>Space</KeyChipUI>
            <TextLink onClick={() => { window.location.hash = "#/home"; }}>Back to Home</TextLink>
            <TextLink onClick={() => { window.location.hash = "#/apps"; }}>Open Apps Directory</TextLink>
          </div>
          <div style={{ fontSize: 13, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 8 }}>
            <Search size={14} />
            <span>Every surface and state inherits from design/tokens.css with zero raw literals.</span>
          </div>
        </div>
      </div>
    </div>
  );
};
