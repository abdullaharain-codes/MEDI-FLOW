import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// Register custom design tokens (design.md section 10) so tailwind-merge does not
// treat custom font-size names (text-page-title, text-section) as conflicting with
// custom text-* color classes (text-foreground, text-primary).
const twMergeWithTheme = extendTailwindMerge({
  extend: {
    theme: {
      text: ["page-title", "section"],
      color: [
        "primary",
        "primary-hover",
        "foreground",
        "muted-foreground",
        "surface",
        "background",
        "border",
        "input-border",
        "success",
        "warning",
        "danger",
        "info",
      ],
      radius: ["control", "card"],
    },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return twMergeWithTheme(clsx(inputs));
}
