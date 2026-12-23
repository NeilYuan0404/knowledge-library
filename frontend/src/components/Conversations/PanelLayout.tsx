import { useEffect, useLayoutEffect, useRef, useState } from "react"

import { cn } from "@/lib/utils"
import { GAP_WIDTH, PanelGap } from "./PanelGap"

interface PanelLayoutProps {
  /** The current page */
  children: React.ReactNode
  /** What the panel holds */
  panel: React.ReactNode
  open: boolean
  /** The width the User chose, in pixels, if they have */
  width: number | undefined
  onResize: (width: number) => void
  /** Called when the User presses Escape while the panel covers the page */
  onDismiss: () => void
}

// Tailwind's md, from which the panel is beside the page rather than over it
const BESIDE_PAGE = "(min-width: 48rem)"
const DEFAULT_WIDTH = 384
const MIN_WIDTH = 320
// About a phone's width, which every page is laid out for
const MIN_PAGE_WIDTH = 400
// Around the panel when beside the page, except at the gap
const MARGIN = 8

/**
 * Where the Conversation panel sits, whatever it holds: beside the current
 * page when wide, and over it, below the top bar, when narrow.
 */
export function PanelLayout({
  children,
  panel,
  open,
  width: chosen = DEFAULT_WIDTH,
  onResize,
  onDismiss,
}: PanelLayoutProps) {
  // Loaded once it is first opened, then only hidden, so that closing it
  // keeps a question being typed or answered
  const [opened, setOpened] = useState(open)
  if (open && !opened) setOpened(true)

  const layout = useRef<HTMLDivElement>(null)
  const [available, setAvailable] = useState(0)
  useLayoutEffect(() => {
    const element = layout.current
    if (!element) return
    const measure = () => setAvailable(element.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!open) return
    const dismiss = (event: KeyboardEvent) => {
      // Not one that closed a menu or dialog, or an input method's own
      if (event.key !== "Escape" || event.defaultPrevented) return
      if (event.isComposing || window.matchMedia(BESIDE_PAGE).matches) return
      onDismiss()
    }
    document.addEventListener("keydown", dismiss)
    return () => document.removeEventListener("keydown", dismiss)
  }, [open, onDismiss])

  // Set only while the User is dragging, and theirs once they let go
  const [dragged, setDragged] = useState<number>()
  const max = Math.max(
    available - MIN_PAGE_WIDTH - GAP_WIDTH - MARGIN,
    MIN_WIDTH,
  )
  // Only what is shown fits the window: the width they chose is kept
  const width = Math.min(Math.max(dragged ?? chosen, MIN_WIDTH), max)

  return (
    <div ref={layout} className="flex items-start">
      {/* A container, so that a page lays itself out by the room it has
          and not by the window's. While covered it is out of reach, of the
          keyboard and screen readers too. */}
      <div
        className={cn(
          "@container min-w-0 flex-1",
          open && "invisible md:visible",
        )}
      >
        {children}
      </div>
      {open && (
        <PanelGap
          width={width}
          min={MIN_WIDTH}
          max={max}
          onDrag={setDragged}
          onResize={onResize}
        />
      )}
      {opened && (
        <aside
          aria-label="Conversation"
          hidden={!open}
          style={
            {
              "--panel-width": `${width}px`,
              "--panel-margin": `${MARGIN}px`,
            } as React.CSSProperties
          }
          className={cn(
            "overflow-y-auto overscroll-contain bg-background",
            "fixed inset-x-0 top-top-bar bottom-0 z-5",
            "md:sticky md:inset-x-auto md:top-[calc(var(--spacing-top-bar)+var(--panel-margin))] md:bottom-auto md:my-(--panel-margin) md:mr-(--panel-margin) md:h-[calc(100svh-var(--spacing-top-bar)-2*var(--panel-margin))] md:w-(--panel-width) md:shrink-0 md:rounded-lg md:border md:bg-card",
          )}
        >
          {panel}
        </aside>
      )}
    </div>
  )
}
