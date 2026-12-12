"use client";

import { useEffect, useState } from "react";

interface AvatarProps {
  name: string;
  src?: string | null;
  size?: "xs" | "sm" | "md" | "lg" | "xl";
}

const SIZE_MAP = {
  xs: "h-7 w-7 text-xs",
  sm: "h-9 w-9 text-sm",
  md: "h-11 w-11 text-base",
  lg: "h-14 w-14 text-lg",
  xl: "h-28 w-28 text-3xl",
};

const PALETTE = [
  "bg-[#a84e30] text-[#faf8f5]",
  "bg-[#8a5d2e] text-[#faf8f5]",
  "bg-[#3d6658] text-[#faf8f5]",
  "bg-[#3e5975] text-[#faf8f5]",
  "bg-[#654c73] text-[#faf8f5]",
  "bg-[#8a4352] text-[#faf8f5]",
];

function pickColor(name: string): string {
  const clean = name.trim().toLowerCase();
  let hash = 0;
  for (let i = 0; i < clean.length; i += 1) {
    hash = (hash * 31 + clean.charCodeAt(i)) >>> 0;
  }
  return PALETTE[hash % PALETTE.length];
}

export default function Avatar({ name, src, size = "md" }: AvatarProps) {
  const cleanSrc = src?.trim() || "";
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [cleanSrc]);

  const classes = `${SIZE_MAP[size]} rounded-full`;

  if (cleanSrc && !failed) {
    return (
      <img
        src={cleanSrc}
        alt={name}
        loading="lazy"
        onError={() => setFailed(true)}
        className={`${classes} shrink-0 border border-[var(--border)] bg-[var(--surface-2)] object-cover`}
      />
    );
  }

  const initial = (name || "?").trim().charAt(0).toUpperCase();
  const color = pickColor(name || "?");

  return (
    <div
      aria-hidden="true"
      className={`${classes} ${color} flex shrink-0 items-center justify-center border border-black/10 font-editorial font-semibold select-none`}
    >
      {initial}
    </div>
  );
}
