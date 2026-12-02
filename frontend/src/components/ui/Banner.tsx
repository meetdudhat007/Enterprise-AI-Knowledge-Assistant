import type { ReactNode } from "react";
import { Icon } from "./Icon";

export type BannerTone = "info" | "success" | "warning" | "error";

interface BannerProps {
  tone?: BannerTone;
  children: ReactNode;
  onDismiss?: () => void;
}

export function Banner({ tone = "info", children, onDismiss }: BannerProps) {
  return (
    <div
      className={`ui-banner ui-banner--${tone}`}
      role={tone === "error" ? "alert" : "status"}
    >
      <span className="ui-banner-icon">
        <Icon name={tone === "success" ? "check" : "alert"} size={16} />
      </span>
      <div className="ui-banner-content">{children}</div>
      {onDismiss && (
        <button
          type="button"
          className="ui-icon-button"
          aria-label="Dismiss message"
          onClick={onDismiss}
        >
          <Icon name="close" size={14} />
        </button>
      )}
    </div>
  );
}
