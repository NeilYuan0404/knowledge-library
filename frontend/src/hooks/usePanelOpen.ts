import { useState } from "react"

const storageKey = (userId: string) => `conversation-panel-open:${userId}`

/**
 * Whether the Conversation panel is open, remembered in this browser for each
 * User; closed until they first open it, and while who they are is unknown.
 */
export function usePanelOpen(userId: string | undefined) {
  const [shown, setShown] = useState<{ userId?: string; open: boolean }>({
    open: false,
  })

  // Another User, or one only now known: theirs rather than the last one's
  if (shown.userId !== userId) {
    setShown({
      userId,
      open: !!userId && localStorage.getItem(storageKey(userId)) === "true",
    })
  }

  const setOpen = (open: boolean) => {
    if (!userId) return
    localStorage.setItem(storageKey(userId), String(open))
    setShown({ userId, open })
  }

  return [shown.userId === userId && shown.open, setOpen] as const
}
