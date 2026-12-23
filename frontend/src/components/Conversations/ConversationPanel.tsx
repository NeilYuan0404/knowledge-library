import { useMutation, useQueryClient } from "@tanstack/react-query"

import { ConversationsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useCurrentConversation } from "@/hooks/useCurrentConversation"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { ConversationContent } from "./ConversationContent"
import { type QuestionData, QuestionForm } from "./QuestionForm"

/**
 * What the Conversation panel holds: the User's current Conversation, or a
 * form to start one. Where it sits is up to `PanelLayout`.
 */
export function ConversationPanel({ userId }: { userId: string }) {
  const { current, makeCurrent } = useCurrentConversation(userId)
  const conversationId = current.data

  return (
    <div className="flex flex-col gap-6 p-4 md:p-6">
      <header className="flex min-h-9 items-center justify-between gap-4">
        <h2 className="text-xl heading">Conversation</h2>
        {conversationId && (
          <Button variant="outline" size="sm" onClick={() => makeCurrent(null)}>
            New question
          </Button>
        )}
      </header>
      {conversationId ? (
        // By id, so nothing typed or pending in one moves to another
        <ConversationContent
          key={conversationId}
          conversationId={conversationId}
        />
      ) : conversationId === null ? (
        <StartConversation onStarted={makeCurrent} />
      ) : current.isError ? (
        <LoadFailed
          message="The Conversation could not be loaded."
          onRetry={() => current.refetch()}
        />
      ) : (
        <Skeleton className="h-64 w-full" />
      )}
    </div>
  )
}

function StartConversation({
  onStarted,
}: {
  onStarted: (conversationId: string) => void
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const ask = useMutation({
    mutationFn: (data: QuestionData) =>
      ConversationsService.startConversation({ body: data }),
    onSuccess: ({ data: conversation }) => {
      queryClient.setQueryData(["conversations", conversation.id], conversation)
      queryClient.invalidateQueries({
        queryKey: ["conversations"],
        exact: true,
      })
      onStarted(conversation.id)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-6">
      <p className="text-muted-foreground">
        Answered only from the Documents you can read, each one it uses cited.
        Only you can see this Conversation.
      </p>
      <QuestionForm
        label="Question"
        placeholder="How many days off do I get?"
        rows={4}
        pending={ask.isPending}
        onAsk={ask.mutateAsync}
      />
    </div>
  )
}
