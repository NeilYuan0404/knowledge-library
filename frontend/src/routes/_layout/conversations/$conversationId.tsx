import { createFileRoute, Link } from "@tanstack/react-router"

import { PageHeader } from "@/components/Common/PageHeader"
import { ConversationContent } from "@/components/Conversations/ConversationContent"
import { Button } from "@/components/ui/button"

export const Route = createFileRoute("/_layout/conversations/$conversationId")({
  component: ConversationPage,
  head: () => ({
    meta: [{ title: "Conversation - Knowledge Library" }],
  }),
})

function ConversationPage() {
  const { conversationId } = Route.useParams()

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <PageHeader
        title="Conversation"
        actions={
          <Button variant="outline" asChild>
            <Link to="/conversations">New question</Link>
          </Button>
        }
      />
      <ConversationContent
        key={conversationId}
        conversationId={conversationId}
      />
    </div>
  )
}
