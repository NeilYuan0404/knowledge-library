import { useState } from "react"

import { cn } from "@/lib/utils"

interface PanelLayoutProps {
  /** The current page */
  children: React.ReactNode
  /** What the panel holds */
  panel: React.ReactNode
  open: boolean
}

/**
 * Where the Conversation panel sits, whatever it holds: beside the current
 * page when wide, and over it, below the top bar, when narrow.
 */
export function PanelLayout({ children, panel, open }: PanelLayoutProps) {
  // Loaded once it is first opened, then only hidden, so that closing it
  // keeps a question being typed or answered
  const [opened, setOpened] = useState(open)
  if (open && !opened) setOpened(true)

  return (
    <div className="flex items-start">
      <div className="min-w-0 flex-1">{children}</div>
      {opened && (
        <aside
          aria-label="Conversation"
          hidden={!open}
          className={cn(
            "overflow-y-auto overscroll-contain bg-background",
            "fixed inset-x-0 top-14 bottom-0 z-5",
            "md:sticky md:inset-x-auto md:bottom-auto md:h-[calc(100svh-3.5rem)] md:w-96 md:shrink-0 md:border-l",
          )}
        >
          {panel}
        </aside>
      )}
    </div>
  )
}
