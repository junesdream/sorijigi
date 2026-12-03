"use client";

import { useState, type ReactNode } from "react";
import { Tooltip } from "radix-ui";

// A tooltip for the seal and the title: it opens on hover and on keyboard focus (Radix), and on
// tap, which Radix leaves out for touch screens. A tap elsewhere or Escape closes it.
export function BrandTooltip({ hint, children }: { hint: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Tooltip.Provider delayDuration={150}>
      <Tooltip.Root open={open} onOpenChange={setOpen}>
        <Tooltip.Trigger asChild>
          <div
            tabIndex={0}
            className="flex cursor-help items-center justify-center gap-3 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            onClick={(event) => {
              // Radix closes on click; a tap should open (or keep it open) instead.
              event.preventDefault();
              setOpen(true);
            }}
          >
            {children}
          </div>
        </Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content
            sideOffset={8}
            className="z-50 max-w-[calc(100vw-2rem)] rounded-lg border border-neon-cyan bg-popover px-3 py-1.5 text-center text-sm text-popover-foreground shadow-[0_0_14px_color-mix(in_oklch,var(--sw-cyan)_40%,transparent)] animate-in fade-in-0 zoom-in-95"
          >
            {hint}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </Tooltip.Provider>
  );
}
