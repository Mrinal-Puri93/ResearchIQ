import * as React from "react";
import { createPortal } from "react-dom";
import { cn } from "@/lib/utils";

export type HoverCardSide = "top" | "right" | "bottom" | "left";
export type HoverCardAlign = "start" | "center" | "end";

export interface HoverCardProps {
  content: React.ReactNode;
  children: React.ReactNode;
  side?: HoverCardSide;
  align?: HoverCardAlign;
  sideOffset?: number;
  openDelay?: number;
  closeDelay?: number;
  disabled?: boolean;
  className?: string;
  triggerClassName?: string;
  /** Optional accessible label describing the trigger when hovered or focused. */
  ariaLabel?: string;
}

interface Coordinates {
  top: number;
  left: number;
}

function clamp(val: number, min: number, max: number): number {
  return Math.min(Math.max(val, min), max);
}

/**
 * Computes viewport-safe fixed coordinates for the floating HoverCard popup,
 * flipping sides automatically when near a screen edge.
 */
function computePopupPosition(
  triggerRect: DOMRect,
  popupRect: DOMRect,
  preferredSide: HoverCardSide,
  align: HoverCardAlign,
  sideOffset: number
): Coordinates {
  const padding = 12;
  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 800;

  let side = preferredSide;
  if (side === "bottom" && triggerRect.bottom + sideOffset + popupRect.height > vh - padding) {
    if (triggerRect.top - sideOffset - popupRect.height >= padding) side = "top";
  } else if (side === "top" && triggerRect.top - sideOffset - popupRect.height < padding) {
    if (triggerRect.bottom + sideOffset + popupRect.height <= vh - padding) side = "bottom";
  } else if (side === "right" && triggerRect.right + sideOffset + popupRect.width > vw - padding) {
    if (triggerRect.left - sideOffset - popupRect.width >= padding) side = "left";
  } else if (side === "left" && triggerRect.left - sideOffset - popupRect.width < padding) {
    if (triggerRect.right + sideOffset + popupRect.width <= vw - padding) side = "right";
  }

  let top = 0;
  let left = 0;

  if (side === "bottom") {
    top = triggerRect.bottom + sideOffset;
  } else if (side === "top") {
    top = triggerRect.top - popupRect.height - sideOffset;
  } else if (side === "right") {
    left = triggerRect.right + sideOffset;
  } else {
    left = triggerRect.left - popupRect.width - sideOffset;
  }

  if (side === "bottom" || side === "top") {
    if (align === "start") {
      left = triggerRect.left;
    } else if (align === "end") {
      left = triggerRect.right - popupRect.width;
    } else {
      left = triggerRect.left + triggerRect.width / 2 - popupRect.width / 2;
    }
  } else {
    if (align === "start") {
      top = triggerRect.top;
    } else if (align === "end") {
      top = triggerRect.bottom - popupRect.height;
    } else {
      top = triggerRect.top + triggerRect.height / 2 - popupRect.height / 2;
    }
  }

  return {
    top: clamp(top, padding, Math.max(padding, vh - popupRect.height - padding)),
    left: clamp(left, padding, Math.max(padding, vw - popupRect.width - padding)),
  };
}

/**
 * Rich hover popup with delayed trigger, zero-flicker pointer bridge into the
 * floating card, keyboard focus support, Escape dismissal, and touch safety.
 */
export function HoverCard({
  content,
  children,
  side = "bottom",
  align = "start",
  sideOffset = 8,
  openDelay = 220,
  closeDelay = 120,
  disabled = false,
  className,
  triggerClassName,
  ariaLabel,
}: HoverCardProps) {
  const [open, setOpen] = React.useState(false);
  const [coords, setCoords] = React.useState<Coordinates>({ top: -9999, left: -9999 });

  const triggerRef = React.useRef<HTMLSpanElement | null>(null);
  const popupRef = React.useRef<HTMLDivElement | null>(null);
  const openTimerRef = React.useRef<number | null>(null);
  const closeTimerRef = React.useRef<number | null>(null);
  const lastTouchTimeRef = React.useRef<number>(0);

  const clearTimers = React.useCallback(() => {
    if (openTimerRef.current !== null) {
      window.clearTimeout(openTimerRef.current);
      openTimerRef.current = null;
    }
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }, []);

  const scheduleOpen = React.useCallback(
    (immediate = false) => {
      if (disabled) return;
      clearTimers();
      if (immediate || openDelay <= 0) {
        setOpen(true);
        return;
      }
      openTimerRef.current = window.setTimeout(() => {
        setOpen(true);
      }, openDelay);
    },
    [clearTimers, disabled, openDelay]
  );

  const scheduleClose = React.useCallback(
    (immediate = false) => {
      clearTimers();
      if (immediate || closeDelay <= 0) {
        setOpen(false);
        return;
      }
      closeTimerRef.current = window.setTimeout(() => {
        setOpen(false);
      }, closeDelay);
    },
    [clearTimers, closeDelay]
  );

  const updatePosition = React.useCallback(() => {
    if (!triggerRef.current || !popupRef.current) return;
    const triggerRect = triggerRef.current.getBoundingClientRect();
    const popupRect = popupRef.current.getBoundingClientRect();
    setCoords(computePopupPosition(triggerRect, popupRect, side, align, sideOffset));
  }, [align, side, sideOffset]);

  React.useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
    const handleReposition = () => updatePosition();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        scheduleClose(true);
      }
    };
    window.addEventListener("scroll", handleReposition, true);
    window.addEventListener("resize", handleReposition);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("scroll", handleReposition, true);
      window.removeEventListener("resize", handleReposition);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, scheduleClose, updatePosition]);

  React.useEffect(() => {
    return () => clearTimers();
  }, [clearTimers]);

  if (disabled || !content) {
    return <>{children}</>;
  }

  return (
    <>
      <span
        ref={triggerRef}
        aria-label={ariaLabel}
        className={cn("inline-flex max-w-full", triggerClassName)}
        onTouchStart={() => {
          lastTouchTimeRef.current = Date.now();
        }}
        onMouseEnter={() => {
          if (Date.now() - lastTouchTimeRef.current < 600) return;
          scheduleOpen(false);
        }}
        onMouseLeave={() => {
          if (Date.now() - lastTouchTimeRef.current < 600) return;
          scheduleClose(false);
        }}
        onFocus={() => scheduleOpen(true)}
        onBlur={(event) => {
          const nextFocused = event.relatedTarget as Node | null;
          if (popupRef.current && nextFocused && popupRef.current.contains(nextFocused)) {
            return;
          }
          scheduleClose(false);
        }}
      >
        {children}
      </span>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={popupRef}
            role="dialog"
            aria-modal="false"
            data-state="open"
            style={{
              position: "fixed",
              top: `${coords.top}px`,
              left: `${coords.left}px`,
            }}
            onMouseEnter={() => clearTimers()}
            onMouseLeave={() => scheduleClose(false)}
            className={cn(
              "rq-hovercard-content rq-glass z-50 w-72 max-w-[calc(100vw-24px)] rounded-[14px] border border-border bg-card p-3.5 text-xs text-card-foreground shadow-lg dark:border-[#292929] dark:bg-[#151515]/88 dark:text-white dark:shadow-2xl",
              className
            )}
          >
            {content}
          </div>,
          document.body
        )}
    </>
  );
}
