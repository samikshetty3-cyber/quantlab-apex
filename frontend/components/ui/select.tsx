import * as React from "react";

import { controlClass } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export interface SelectOption {
  value: string;
  label: string;
}

const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement> & { options: SelectOption[] }
>(({ className, options, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      controlClass,
      "cursor-pointer appearance-none bg-[linear-gradient(45deg,transparent_50%,#64748b_50%),linear-gradient(135deg,#64748b_50%,transparent_50%)] bg-[position:calc(100%-12px)_50%,calc(100%-8px)_50%] bg-[size:4px_4px,4px_4px] bg-no-repeat pr-7",
      className,
    )}
    {...props}
  >
    {options.map((option) => (
      <option key={option.value} value={option.value} className="bg-surface text-ink">
        {option.label}
      </option>
    ))}
  </select>
));
Select.displayName = "Select";

export { Select };
