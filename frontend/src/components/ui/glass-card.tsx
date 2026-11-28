import * as React from "react";

import { Card, type CardProps } from "@/components/ui/card";

export interface GlassCardProps extends Omit<CardProps, "variant"> {}

/**
 * Translucent glassmorphic surface card with 14px radius, 16px backdrop blur,
 * subtle borders, soft shadow, and 180ms 1.02 hover scale when interactive.
 */
export const GlassCard = React.forwardRef<HTMLDivElement, GlassCardProps>(
  ({ interactive = false, className, ...props }, ref) => (
    <Card
      ref={ref}
      variant="glass"
      interactive={interactive}
      className={className}
      {...props}
    />
  )
);
GlassCard.displayName = "GlassCard";
