import { createFileRoute, Link } from "@tanstack/react-router"

import { ConversationsService } from "@/client"
import { PagedList } from "@/components/Common/PagedList"
import { AskQuestion } from "@/components/Conversations/AskQuestion"

export const Route = createFileRoute("/_layout/conversations/")({
  component: Conversations,
  head: () => ({
    meta: [{ title: "Conversations - Knowledge Library" }],
  }),
})

function Conversations() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <AskQuestion />
      <section
        aria-labelledby="your-conversations"
        className="flex flex-col gap-3"
      >
        <h2
          id="your-conversations"
          className="text-xl font-semibold tracking-tight"
        >
          Your Conversations
        </h2>
        <ConversationList />
      </section>
    </div>
  )
}

function ConversationList() {
  return (
    <PagedList
      name="Conversations"
      queryKey={["conversations"]}
      readPage={async (skip, limit) =>
        (
          await ConversationsService.readConversations({
            query: { skip, limit },
          })
        ).data
      }
      failedMessage="Your Conversations could not be loaded."
      emptyMessage="You have not asked anything yet. Your Conversations will appear here."
      renderItem={(conversation) => (
        <li key={conversation.id} className="flex flex-col gap-1 px-4 py-3">
          <Link
            to="/conversations/$conversationId"
            params={{ conversationId: conversation.id }}
            className="self-start font-medium wrap-anywhere hover:text-primary hover:underline"
          >
            {conversation.title}
          </Link>
          {conversation.created_at && (
            <span className="text-sm text-muted-foreground">
              {new Date(conversation.created_at).toLocaleDateString()}
            </span>
          )}
        </li>
      )}
    />
  )
}
