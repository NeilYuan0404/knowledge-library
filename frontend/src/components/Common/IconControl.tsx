import { Link, type LinkProps } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

interface IconControlProps
  extends Omit<React.ComponentProps<typeof Button>, "asChild" | "children"> {
  icon: LucideIcon
  /** Its accessible name, shown below the icon on hover or keyboard focus */
  name: string
  /** Where it leads; without it, the control is a button */
  link?: LinkProps
  /** Whether what it shows and hides is open, for a control that does so */
  expanded?: boolean
}

/** An icon-only control, such as those in the top bar. */
export function IconControl({
  icon: Icon,
  name,
  link,
  expanded,
  className,
  ...props
}: IconControlProps) {
  const content = (
    <>
      <Icon className="size-5" />
      {/* Transparent rather than hidden, so it always names the control. An
          open menu of the control's own takes its place. */}
      <span className="pointer-events-none absolute top-full left-1/2 z-10 mt-1 -translate-x-1/2 rounded-md border bg-popover px-2 py-1 text-xs font-medium text-popover-foreground opacity-0 shadow-md transition-opacity group-hover/icon-control:opacity-100 group-focus-visible/icon-control:opacity-100 group-data-[state=open]/icon-control:opacity-0">
        {name}
      </span>
    </>
  )

  return (
    <Button
      variant="ghost"
      size="icon"
      className={cn(
        "group/icon-control relative text-muted-foreground hover:text-foreground",
        expanded !== undefined &&
          "aria-expanded:bg-primary/10 aria-expanded:text-primary",
        className,
      )}
      asChild={!!link}
      aria-expanded={expanded}
      {...props}
    >
      {link ? <Link {...link}>{content}</Link> : content}
    </Button>
  )
}
