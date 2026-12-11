import { createFileRoute } from "@tanstack/react-router"
import { FileText } from "lucide-react"

import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - Knowledge Library",
      },
    ],
  }),
})

function Dashboard() {
  const { employee: currentEmployee } = useAuth()

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          Hi, {currentEmployee?.full_name || currentEmployee?.email} 👋
        </h1>
        <p className="text-muted-foreground">
          Welcome back, nice to see you again!!!
        </p>
      </div>
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <FileText className="size-8 text-muted-foreground" />
        </div>
        <h2 className="text-lg font-semibold">
          There are no Documents to read yet
        </h2>
        <p className="text-muted-foreground">
          Documents published in your Workspaces will appear here
        </p>
      </div>
    </div>
  )
}
