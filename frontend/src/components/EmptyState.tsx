import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

/** One message, what to do next, one button. */
export function EmptyState({
  icon: Icon,
  title,
  text,
  children,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-xl border border-dashed border-border p-6">
      <Icon className="size-5 text-muted-foreground" aria-hidden />
      <h2 className="text-base font-medium">{title}</h2>
      <p className="max-w-prose text-sm text-muted-foreground">{text}</p>
      {children && <div className="pt-1">{children}</div>}
    </div>
  );
}
