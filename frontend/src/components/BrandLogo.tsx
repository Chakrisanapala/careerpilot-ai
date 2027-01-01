import React from "react";

interface Props {
  size?: number;
  compact?: boolean;
  className?: string;
}

/** Original CareerPilot AI soft blush & charcoal paper-plane mark. */
export const BrandLogo: React.FC<Props> = ({ size = 28, compact = false, className = "" }) => (
  <div className={`inline-flex items-center gap-2 select-none ${className}`}>
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="36" height="36" rx="10" style={{ fill: "var(--pink-primary)" }} />
      <path
        d="M9.5 23.5C7.8 19.3 9.1 14.3 12.8 11.4"
        stroke="#B84468"
        strokeOpacity="0.45"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M27.2 9.4L10.3 16.6L16.5 19.1L23.7 12.9L18.3 20.6L21.2 26.4L27.2 9.4Z"
        style={{ fill: "#182421" }}
      />
      <circle cx="9.2" cy="25.2" r="2" fill="#B84468" />
    </svg>
    {!compact && (
      <span
        className="text-[19px] font-bold tracking-tight whitespace-nowrap"
        style={{ color: "var(--text-primary)", lineHeight: 1 }}
      >
        CareerPilot<span style={{ color: "var(--pink-accent)" }}> AI</span>
      </span>
    )}
  </div>
);
