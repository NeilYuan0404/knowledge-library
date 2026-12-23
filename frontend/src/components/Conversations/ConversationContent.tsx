import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { FileText } from "lucide-react"

import { type ConversationMessagePublic, ConversationsService } from "@/client"
import { CenteredMessage } from "@/components/Common/CenteredMessage"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { isNotFound } from "@/utils/isNotFound"
import { isSignedIn } from "@/utils/isSignedIn"
import { type QuestionData, QuestionForm } from "./QuestionForm"

/** A Conversation's questions, answers and Sources, and a follow-up form. */
export function ConversationContent({
  userId,
  conversationId,
}: {
  /** Whose it is */
  userId: string
  conversationId: string
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const {
    data: conversation,
    error,
    refetch,
  } = useQuery({
    queryKey: ["conversations", conversationId],
    queryFn: async () =>
      (
        await ConversationsService.readConversation({
          path: { conversation_id: conversationId },
        })
      ).data,
  })
  const followUp = useMutation({
    mutationFn: (data: QuestionData) =>
      ConversationsService.askFollowUp({
        path: { conversation_id: conversationId },
        body: data,
      }),
    onSuccess: ({ data: followed }) => {
      if (!isSignedIn(queryClient, userId)) return
      queryClient.setQueryData(["conversations", conversationId], followed)
    },
    onError: handleError.bind(showErrorToast),
  })

  if (error && isNotFound(error)) {
    return <CenteredMessage>Conversation not found</CenteredMessage>
  }
  if (!conversation) {
    return error ? (
      <LoadFailed
        message="The Conversation could not be loaded."
        onRetry={() => refetch()}
      />
    ) : (
      <Skeleton className="h-64 w-full" />
    )
  }
  return (
    <div className="flex flex-col gap-6">
      <ol className="flex flex-col gap-3">
        {conversation.messages.map((message, index) => (
          <li
            key={index}
            className={
              message.role === "question"
                ? "mt-3 border-t pt-6 first:mt-0 first:border-t-0 first:pt-0"
                : undefined
            }
          >
            <Message message={message} />
          </li>
        ))}
      </ol>
      <div className="border-t pt-6">
        <QuestionForm
          label="Follow-up question"
          placeholder="Ask something more about this"
          rows={2}
          pending={followUp.isPending}
          onAsk={followUp.mutateAsync}
        />
      </div>
    </div>
  )
}

function Message({ message }: { message: ConversationMessagePublic }) {
  if (message.role === "question") {
    return (
      <h3 className="text-lg heading wrap-anywhere whitespace-pre-wrap">
        <span className="sr-only">You asked: </span>
        {message.content}
      </h3>
    )
  }
  return (
    <section aria-label="Answer" className="flex flex-col gap-4">
      {/* Plain text: the answer is the model's, not trusted markup */}
      <p className="leading-7 wrap-anywhere whitespace-pre-wrap">
        {message.content}
      </p>
      {message.citations.length > 0 && (
        <div className="flex flex-col gap-1">
          <h4 className="text-sm font-medium text-muted-foreground">Sources</h4>
          <ul className="flex flex-col gap-1">
            {message.citations.map((citation) => (
              <li key={citation.document_id}>
                {/* By id, so it opens this very Document whatever its title;
                    one since deleted or unreadable opens as unavailable */}
                <Link
                  to="/documents/$documentId"
                  params={{ documentId: citation.document_id }}
                  className="inline-flex max-w-full items-start gap-1.5 text-primary hover:underline"
                >
                  <FileText className="mt-1 size-4 shrink-0" />
                  <span className="min-w-0 wrap-anywhere">
                    {citation.title}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
