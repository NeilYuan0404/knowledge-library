import { useRef, useState } from "react"

interface PanelGapProps {
  /** The panel's width, and the least and most it can be, in pixels */
  width: number
  min: number
  max: number
  /** The width while the User drags, and undefined once they let go */
  onDrag: (width: number | undefined) => void
  /** The width they settled on */
  onResize: (width: number) => void
}

const KEY_STEP = 20

/** In pixels */
export const GAP_WIDTH = 12

/**
 * The gap between the current page and the panel, dragged to size the panel.
 * With the keyboard, arrows size it, and Home and End make it least and most.
 */
export function PanelGap({ width, min, max, onDrag, onResize }: PanelGapProps) {
  // Where the drag began, and the width it has reached once it has moved
  const drag = useRef<{ startX: number; startWidth: number; width?: number }>({
    startX: 0,
    startWidth: 0,
  })
  const [dragging, setDragging] = useState(false)

  const within = (wanted: number) =>
    Math.round(Math.min(Math.max(wanted, min), max))

  return (
    // biome-ignore lint/a11y/useSemanticElements: an <hr> cannot hold the handle
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize Conversation"
      aria-valuenow={width}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      onKeyDown={(event) => {
        // Left alone: Alt and an arrow, for one, goes back a page
        if (event.altKey || event.ctrlKey || event.metaKey) return
        const wanted = {
          ArrowLeft: width + KEY_STEP,
          ArrowRight: width - KEY_STEP,
          Home: min,
          End: max,
        }[event.key]
        if (wanted === undefined) return
        event.preventDefault()
        onResize(within(wanted))
      }}
      // Keeps the pointer from selecting text, and a question from losing focus
      onMouseDown={(event) => event.preventDefault()}
      onPointerDown={(event) => {
        if (event.button !== 0) return
        event.currentTarget.setPointerCapture(event.pointerId)
        drag.current = { startX: event.clientX, startWidth: width }
        setDragging(true)
      }}
      onPointerMove={(event) => {
        if (!dragging) return
        const { startX, startWidth, width: reached } = drag.current
        // A press that has not moved is no choice of width
        if (reached === undefined && event.clientX === startX) return
        // The panel is to the right, so moving left widens it
        drag.current.width = within(startWidth + startX - event.clientX)
        onDrag(drag.current.width)
      }}
      // However the drag ends: released, or taken over by the browser
      onLostPointerCapture={() => {
        setDragging(false)
        onDrag(undefined)
        if (drag.current.width !== undefined) onResize(drag.current.width)
      }}
      style={{ width: GAP_WIDTH }}
      data-dragging={dragging || undefined}
      className="group/gap sticky top-top-bar hidden h-[calc(100svh-var(--spacing-top-bar))] shrink-0 cursor-col-resize touch-none items-center justify-center outline-none select-none md:flex"
    >
      {/* The light, only while dragging */}
      <span className="absolute inset-y-2 w-0.5 rounded-full bg-primary opacity-0 shadow-[0_0_10px_2px_var(--primary)] group-data-dragging/gap:opacity-100 motion-safe:transition-opacity" />
      {/* The handle */}
      <span className="relative h-10 w-1 rounded-full bg-muted-foreground/40 ring-offset-2 ring-offset-background group-hover/gap:bg-muted-foreground group-focus-visible/gap:bg-primary group-focus-visible/gap:ring-2 group-focus-visible/gap:ring-ring group-data-dragging/gap:bg-primary motion-safe:transition-colors" />
    </div>
  )
}
