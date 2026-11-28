import * as React from "react";
import * as RadixTooltip from "@radix-ui/react-tooltip";
import { cn } from "@/lib/utils";

const TooltipProviderContext = React.createContext(false);

export interface TooltipProviderProps extends RadixTooltip.TooltipProviderProps {}

export function TooltipProvider({
  delayDuration = 280,
  skipDelayDuration = 100,
  children,
  ...props
}: TooltipProviderProps) {
  return (
    <TooltipProviderContext.Provider value={true}>
      <RadixTooltip.Provider
        delayDuration={delayDuration}
        skipDelayDuration={skipDelayDuration}
        {...props}
      >
        {children}
      </RadixTooltip.Provider>
    </TooltipProviderContext.Provider>
  );
}

export function Tooltip({ children, ...props }: RadixTooltip.TooltipProps) {
  const hasProvider = React.useContext(TooltipProviderContext);
  if (hasProvider) {
    return <RadixTooltip.Root {...props}>{children}</RadixTooltip.Root>;
  }
  return (
    <TooltipProvider>
      <RadixTooltip.Root {...props}>{children}</RadixTooltip.Root>
    </TooltipProvider>
  );
}

export const TooltipTrigger = RadixTooltip.Trigger;

export const TooltipContent = React.forwardRef<
  React.ElementRef<typeof RadixTooltip.Content>,
  React.ComponentPropsWithoutRef<typeof RadixTooltip.Content>
>(({ className, sideOffset = 6, collisionPadding = 12, ...props }, ref) => (
  <RadixTooltip.Portal>
    <RadixTooltip.Content
      ref={ref}
      sideOffset={sideOffset}
      collisionPadding={collisionPadding}
      className={cn(
        "rq-tooltip-content rq-glass z-50 max-w-xs select-none rounded-[10px] border border-border bg-card px-3 py-1.5 text-xs leading-snug text-card-foreground shadow-md dark:border-[#292929] dark:bg-[#151515]/90 dark:text-white dark:shadow-2xl",
        className
      )}
      {...props}
    />
  </RadixTooltip.Portal>
));
TooltipContent.displayName = RadixTooltip.Content.displayName;

export interface SimpleTooltipProps {
  label: React.ReactNode;
  description?: React.ReactNode;
  side?: "top" | "right" | "bottom" | "left";
  align?: "start" | "center" | "end";
  delayDuration?: number;
  disabled?: boolean;
  asChild?: boolean;
  className?: string;
  children: React.ReactNode;
}

/**
 * Convenience tooltip wrapper with automatic delay, accessible focus handling,
 * and consistent charcoal styling across ResearchIQ.
 */
export function SimpleTooltip({
  label,
  description,
  side = "top",
  align = "center",
  delayDuration,
  disabled = false,
  asChild = true,
  className,
  children,
}: SimpleTooltipProps) {
  if (disabled || !label) {
    return <>{children}</>;
  }

  return (
    <Tooltip delayDuration={delayDuration}>
      <TooltipTrigger asChild={asChild}>
        {asChild ? children : <span className="inline-flex items-center">{children}</span>}
      </TooltipTrigger>
      <TooltipContent side={side} align={align} className={className}>
        <div className="space-y-0.5">
          <div className="font-medium text-foreground dark:text-white">{label}</div>
          {description && (
            <div className="text-[11px] leading-relaxed text-muted-foreground dark:text-[#A1A1AA]">
              {description}
            </div>
          )}
        </div>
      </TooltipContent>
    </Tooltip>
  );
}
