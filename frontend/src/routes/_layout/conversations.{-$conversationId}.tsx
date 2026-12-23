import { createFileRoute, redirect } from "@tanstack/react-router"

// Conversations are read and asked in the panel; the addresses they once had
// as pages lead Home
export const Route = createFileRoute(
  "/_layout/conversations/{-$conversationId}",
)({
  beforeLoad: () => {
    throw redirect({ to: "/", replace: true })
  },
})
