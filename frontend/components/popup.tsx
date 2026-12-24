import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// A form too big for a table cell opens here. Native popover: Esc and click-away close it, no script needed.
export function Popup({ id, label, title, children, variant = "outline", size = "sm" }: {
  id: string; label: string; title: string; children: React.ReactNode; variant?: "default" | "outline"; size?: "sm" | "default";
}) {
  return (
    <>
      <button type="button" popoverTarget={id} className={cn(buttonVariants({ variant, size }), "w-fit")}>{label}</button>
      {/* no display class on the popover itself: it would override the closed state */}
      <div id={id} popover="auto" aria-label={title} className="m-auto max-h-[85vh] w-[min(22rem,calc(100vw-2rem))] overflow-y-auto rounded-lg border bg-popover p-5 text-left text-sm font-normal whitespace-normal text-popover-foreground shadow-xl backdrop:bg-foreground/25">
        <div className="mb-3 flex items-start justify-between gap-3">
          <p className="font-semibold">{title}</p>
          <Button type="button" variant="ghost" size="sm" popoverTarget={id} popoverTargetAction="hide">Close</Button>
        </div>
        {children}
      </div>
    </>
  );
}
