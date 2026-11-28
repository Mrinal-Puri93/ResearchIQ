import * as React from "react";

import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, type, ...props }, ref) => (
    <input
      type={type}
      className={cn(
        "flex h-9 w-full rounded-lg border border-input bg-background px-3 py-1 text-sm shadow-sm transition-colors duration-150 placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 dark:border-[#292929] dark:bg-[#151515] dark:shadow-none dark:hover:border-[#3A3A3A] dark:focus-visible:border-[#A78BFA]/70",
        className
      )}
      ref={ref}
      {...props}
    />
  )
);
Input.displayName = "Input";
