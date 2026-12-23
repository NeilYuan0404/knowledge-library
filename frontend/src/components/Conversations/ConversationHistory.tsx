import { ConversationsService } from "@/client"
import { PagedList } from "@/components/Common/PagedList"

interface ConversationHistoryProps {
  /** The current Conversation, marked in the list */
  currentId: string | null | undefined
  onChoose: (conversationId: string) => void
}

/** The User's own Conversations, newest first, to go on with one of them. */
export function ConversationHistory({
  currentId,
  onChoose,
}: ConversationHistoryProps) {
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
        <li key={conversation.id}>
          <button
            type="button"
            onClick={() => onChoose(conversation.id)}
            className="group flex w-full flex-col gap-1 rounded-lg px-4 py-3 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <span className="font-medium wrap-anywhere group-hover:text-primary group-hover:underline">
              {conversation.title}
            </span>
            <span className="text-sm text-muted-foreground">
              {conversation.created_at &&
                new Date(conversation.created_at).toLocaleDateString()}
              {conversation.id === currentId && " (current)"}
            </span>
          </button>
        </li>
      )}
    />
  )
}
