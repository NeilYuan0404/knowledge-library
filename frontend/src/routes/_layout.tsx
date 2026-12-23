import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"
import { useRef } from "react"

import { ConversationPanel } from "@/components/Conversations/ConversationPanel"
import { PanelLayout } from "@/components/Conversations/PanelLayout"
import { TopBar } from "@/components/TopBar/TopBar"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { usePanelOpen, usePanelWidth } from "@/hooks/usePanelState"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  const { user } = useAuth()
  const [panelOpen, setPanelOpen] = usePanelOpen(user?.id)
  const [panelWidth, setPanelWidth] = usePanelWidth(user?.id)

  const robot = useRef<HTMLButtonElement>(null)

  return (
    <div className="min-h-svh">
      <TopBar
        panelOpen={panelOpen}
        robotRef={robot}
        onTogglePanel={() => setPanelOpen(!panelOpen)}
      />
      <PanelLayout
        open={panelOpen}
        width={panelWidth}
        onResize={setPanelWidth}
        onDismiss={() => {
          setPanelOpen(false)
          robot.current?.focus()
        }}
        panel={
          user && (
            <ConversationPanel
              key={user.id}
              userId={user.id}
              open={panelOpen}
            />
          )
        }
      >
        <main className="mx-auto max-w-7xl px-4 py-6 @3xl:p-8">
          <Outlet />
        </main>
      </PanelLayout>
    </div>
  )
}
