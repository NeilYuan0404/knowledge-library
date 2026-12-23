import { useState } from "react"

/**
 * A value remembered in this browser for each User; none until it is first
 * set, and while who they are is unknown.
 */
function useRemembered(name: string, userId: string | undefined) {
  const [shown, setShown] = useState<{ userId?: string; value: string | null }>(
    { value: null },
  )

  // Another User, or one only now known: theirs rather than the last one's
  if (shown.userId !== userId) {
    setShown({
      userId,
      value: userId ? localStorage.getItem(`${name}:${userId}`) : null,
    })
  }

  const remember = (value: string) => {
    if (!userId) return
    localStorage.setItem(`${name}:${userId}`, value)
    setShown({ userId, value })
  }

  return [shown.userId === userId ? shown.value : null, remember] as const
}

/** Whether the Conversation panel is open; closed until first opened. */
export function usePanelOpen(userId: string | undefined) {
  const [open, remember] = useRemembered("conversation-panel-open", userId)

  return [open === "true", (next: boolean) => remember(String(next))] as const
}

/** How wide the User made the panel, in pixels; undefined until they do. */
export function usePanelWidth(userId: string | undefined) {
  const [width, remember] = useRemembered("conversation-panel-width", userId)

  return [
    Number(width) || undefined,
    (next: number) => remember(String(next)),
  ] as const
}
