import * as React from "react";

import { cn } from "@/lib/utils";

export const controlClass =
  "focus-ring h-8 w-full rounded-sm border border-line bg-input px-2.5 text-xs text-ink placeholder:text-faint hover:border-line-strong disabled:cursor-not-allowed disabled:opacity-50";

const Input = React.forwardRef<HTMLInputElement, React.ComponentProps<"input">>(
  ({ className, type, ...props }, ref) => (
    <input type={type} className={cn(controlClass, "tnum", className)} ref={ref} {...props} />
  ),
);
Input.displayName = "Input";

export { Input };
