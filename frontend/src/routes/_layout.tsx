import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { ConversationPanel } from "@/components/Conversations/ConversationPanel"
import { PanelLayout } from "@/components/Conversations/PanelLayout"
import { TopBar } from "@/components/TopBar/TopBar"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { usePanelOpen } from "@/hooks/usePanelOpen"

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

  return (
    <div className="min-h-svh">
      <TopBar
        panelOpen={panelOpen}
        onTogglePanel={() => setPanelOpen(!panelOpen)}
      />
      <PanelLayout
        open={panelOpen}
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
        <main className="mx-auto max-w-7xl px-4 py-6 md:p-8">
          <Outlet />
        </main>
      </PanelLayout>
    </div>
  )
}
