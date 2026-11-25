"use client";

import React, { useState, useSyncExternalStore } from "react";

interface ObservatoryHeroFieldProps {
  lowEffects?: boolean;
}

function subscribeStaticMode(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }
  const observer = new MutationObserver(onStoreChange);
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-effects"],
  });
  let mq: MediaQueryList | null = null;
  if (typeof window.matchMedia === "function") {
    mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    mq.addEventListener("change", onStoreChange);
  }
  return () => {
    observer.disconnect();
    if (mq) mq.removeEventListener("change", onStoreChange);
  };
}

function getStaticModeSnapshot(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  const attrLow = document.documentElement.dataset.effects === "low";
  const reduced =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return attrLow || reduced;
}

/**
 * Restrained Observatory spectral backdrop scoped strictly inside the hero container.
 * Inspired by React Bits Aurora / Threads aesthetics with zero WebGL or external dependencies,
 * automatically degrading to a crisp static astrolabe hairline grid under Low Effects or
 * prefers-reduced-motion.
 */
export function ObservatoryHeroField({ lowEffects = false }: ObservatoryHeroFieldProps) {
  const hostStaticMode = useSyncExternalStore(
    subscribeStaticMode,
    getStaticModeSnapshot,
    () => false,
  );
  const [pointer, setPointer] = useState<{ x: number; y: number }>({ x: 76, y: 24 });

  const staticMode = lowEffects || hostStaticMode;

  function handlePointerMove(event: React.PointerEvent<HTMLDivElement>) {
    if (staticMode) return;
    const rect = event.currentTarget.parentElement?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return;
    const x = Math.max(10, Math.min(90, ((event.clientX - rect.left) / rect.width) * 100));
    const y = Math.max(10, Math.min(90, ((event.clientY - rect.top) / rect.height) * 100));
    setPointer({ x, y });
  }

  return (
    <div
      aria-hidden="true"
      data-testid="observatory-hero-field"
      data-effects-mode={staticMode ? "static" : "full"}
      onPointerMove={handlePointerMove}
      className="pointer-events-none absolute inset-0 overflow-hidden rounded-2xl select-none"
    >
      {/* Spectral obsidian / light wash */}
      <div
        className="absolute inset-0 transition-opacity duration-500"
        style={{
          background: staticMode
            ? "radial-gradient(64% 80% at 84% 18%, color-mix(in srgb, var(--accent) 12%, transparent), transparent 70%), radial-gradient(48% 60% at 14% 90%, color-mix(in srgb, var(--secondary) 10%, transparent), transparent 72%)"
            : `radial-gradient(56% 78% at ${pointer.x}% ${pointer.y}%, color-mix(in srgb, var(--accent) 17%, transparent), transparent 70%), radial-gradient(52% 68% at 14% 88%, color-mix(in srgb, var(--secondary) 13%, transparent), transparent 74%)`,
        }}
      />

      {/* Precision hairline coordinate mesh */}
      <div
        className="absolute inset-0 opacity-30"
        style={{
          backgroundImage:
            "linear-gradient(to right, color-mix(in srgb, var(--border) 55%, transparent) 1px, transparent 1px), linear-gradient(to bottom, color-mix(in srgb, var(--border) 55%, transparent) 1px, transparent 1px)",
          backgroundSize: "36px 36px",
          maskImage: "radial-gradient(ellipse 85% 85% at 72% 35%, #000 18%, transparent 82%)",
          WebkitMaskImage:
            "radial-gradient(ellipse 85% 85% at 72% 35%, #000 18%, transparent 82%)",
        }}
      />

      {/* Astrolabe orbital geometry */}
      <svg
        viewBox="0 0 640 360"
        fill="none"
        className="absolute -right-12 -top-10 h-[340px] w-[520px] opacity-45 sm:opacity-60"
      >
        <defs>
          <radialGradient id="aether-node-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.9" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </radialGradient>
        </defs>
        <g transform="translate(390 165)">
          <circle r="156" stroke="var(--border)" strokeWidth="1" strokeDasharray="3 7" />
          <circle r="118" stroke="var(--accent)" strokeOpacity="0.28" strokeWidth="1" />
          <circle r="76" stroke="var(--secondary)" strokeOpacity="0.26" strokeWidth="1" strokeDasharray="6 6" />
          <line x1="-180" y1="0" x2="180" y2="0" stroke="var(--border)" strokeOpacity="0.45" strokeWidth="0.75" />
          <line x1="0" y1="-160" x2="0" y2="160" stroke="var(--border)" strokeOpacity="0.45" strokeWidth="0.75" />
          <g className={staticMode ? "" : "origin-center animate-[spin_56s_linear_infinite]"}>
            <circle cx="118" cy="0" r="3.2" fill="var(--accent)" />
            <circle cx="118" cy="0" r="10" fill="url(#aether-node-glow)" />
          </g>
          <g className={staticMode ? "" : "origin-center animate-[spin_38s_linear_infinite_reverse]"}>
            <circle cx="-54" cy="-54" r="2.6" fill="var(--secondary)" />
          </g>
        </g>
      </svg>
    </div>
  );
}
