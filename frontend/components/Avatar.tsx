"use client";

interface AvatarProps {
  name: string;
  src?: string | null;
  size?: "xs" | "sm" | "md" | "lg" | "xl";
}

const SIZE_MAP = {
  xs: "h-7 w-7 text-xs rounded-lg",
  sm: "h-9 w-9 text-sm rounded-xl",
  md: "h-11 w-11 text-base rounded-xl",
  lg: "h-14 w-14 text-lg rounded-2xl",
  xl: "h-28 w-28 text-3xl rounded-2xl",
};

export default function Avatar({ name, src, size = "md" }: AvatarProps) {
  const classes = SIZE_MAP[size];
  if (src) {
    return (
      <img
        src={src}
        alt={name}
        loading="lazy"
        className={`${classes} shrink-0 border border-[var(--border)] bg-[var(--surface-2)] object-cover`}
      />
    );
  }
  const initial = (name || "?").trim().charAt(0).toUpperCase();
  return (
    <div
      aria-hidden="true"
      className={`${classes} flex shrink-0 items-center justify-center border border-[var(--border)] bg-[var(--accent-soft)] font-editorial font-semibold text-[var(--accent)]`}
    >
      {initial}
    </div>
  );
}
