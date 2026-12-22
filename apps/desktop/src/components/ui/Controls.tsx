import React, { useLayoutEffect, useRef, useState } from "react";
import { Check } from "lucide-react";

export type ButtonVariant = "primary" | "secondary" | "tonal" | "ghost" | "destructive";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  filledDanger?: boolean;
  leftIcon?: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  variant = "secondary",
  size = "md",
  loading = false,
  filledDanger = false,
  leftIcon,
  disabled,
  className = "",
  children,
  ...rest
}) => {
  const sizeCls = size === "sm" ? "ui-btn-sm" : size === "lg" ? "ui-btn-lg" : "";
  const dangerCls = variant === "destructive" && filledDanger ? "is-filled" : "";
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`ui-btn ui-btn-${variant} ${sizeCls} ${dangerCls} ${className}`.trim()}
    >
      {loading ? <span className="ui-spinner" aria-hidden="true" /> : leftIcon}
      <span>{children}</span>
    </button>
  );
};

export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
}

export const IconButton: React.FC<IconButtonProps> = ({ label, className = "", children, ...rest }) => (
  <button
    type="button"
    title={label}
    aria-label={label}
    {...rest}
    className={`ui-icon-btn ${className}`.trim()}
  >
    {children}
  </button>
);

export interface SegmentedOption<T extends string> {
  id: T;
  label: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
}: {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (id: T) => void;
  ariaLabel: string;
}) {
  const trackRef = useRef<HTMLDivElement>(null);
  const [ind, setInd] = useState<{ left: number; width: number }>({ left: 0, width: 0 });

  useLayoutEffect(() => {
    const idx = Math.max(0, options.findIndex((o) => o.id === value));
    const el = trackRef.current?.querySelectorAll("button")[idx] as HTMLButtonElement | undefined;
    if (el) {
      setInd({ left: el.offsetLeft - 3, width: el.offsetWidth });
    }
  }, [value, options]);

  return (
    <div ref={trackRef} className="ui-segmented" role="group" aria-label={ariaLabel}>
      {ind.width > 0 && (
        <span
          className="ui-segmented-indicator"
          aria-hidden="true"
          style={{ width: ind.width, transform: `translateX(${ind.left}px)` }}
        />
      )}
      {options.map((opt) => (
        <button
          key={opt.id}
          type="button"
          aria-pressed={value === opt.id}
          onClick={() => onChange(opt.id)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

export const Switch: React.FC<{
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  disabled?: boolean;
}> = ({ checked, onChange, label, disabled = false }) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    aria-label={label}
    disabled={disabled}
    className={`ui-switch ${checked ? "is-on" : ""}`}
    onClick={() => onChange(!checked)}
  >
    <span className="ui-switch-knob" />
  </button>
);

export const Checkbox: React.FC<{
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  radio?: boolean;
}> = ({ checked, onChange, label, radio = false }) => (
  <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer", fontSize: 13.5 }}>
    <button
      type="button"
      role={radio ? "radio" : "checkbox"}
      aria-checked={checked}
      aria-label={label}
      className={`ui-check ${radio ? "is-radio" : ""} ${checked ? "is-checked" : ""}`}
      onClick={() => onChange(!checked)}
    >
      {checked && (radio ? <span style={{ width: 7, height: 7, borderRadius: "50%", background: "currentColor" }} /> : <Check size={12} strokeWidth={3} />)}
    </button>
    <span>{label}</span>
  </label>
);

export const Input: React.FC<React.InputHTMLAttributes<HTMLInputElement>> = ({ className = "", ...rest }) => (
  <input {...rest} className={`ui-input ${className}`.trim()} />
);

export const KeyChipUI: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <kbd className="ui-keychip mono">{children}</kbd>
);

export const StatusBadge: React.FC<{
  tone?: "neutral" | "connected" | "reconnect" | "danger";
  icon?: React.ReactNode;
  children: React.ReactNode;
}> = ({ tone = "neutral", icon, children }) => (
  <span className="ui-badge" data-tone={tone}>
    {icon ?? <span className="ui-badge-dot" aria-hidden="true" />}
    <span>{children}</span>
  </span>
);

export const TextLink: React.FC<React.ButtonHTMLAttributes<HTMLButtonElement>> = ({ className = "", children, ...rest }) => (
  <button type="button" {...rest} className={`ui-link ${className}`.trim()}>
    {children}
  </button>
);
