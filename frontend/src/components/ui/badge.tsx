import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-transparent bg-secondary text-secondary-foreground dark:border-[#292929]",
        outline: "text-foreground dark:border-[#292929]",
        success:
          "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:border-[#34D399]/30 dark:bg-[#34D399]/10 dark:text-[#34D399]",
        info:
          "border-blue-500/30 bg-blue-500/10 text-blue-600 dark:border-[#60A5FA]/30 dark:bg-[#60A5FA]/10 dark:text-[#60A5FA]",
        warning:
          "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:border-[#FBBF24]/30 dark:bg-[#FBBF24]/10 dark:text-[#FBBF24]",
        destructive: "border-destructive/30 bg-destructive/10 text-destructive",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}
