import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { FileText } from "lucide-react"

import { type ConversationMessagePublic, ConversationsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  type QuestionData,
  QuestionForm,
} from "@/components/Conversations/QuestionForm"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/conversations/$conversationId")({
  component: ConversationPage,
  head: () => ({
    meta: [{ title: "Conversation - Knowledge Library" }],
  }),
})

const isNotFound = (error: Error) =>
  error instanceof AxiosError && error.response?.status === 404

function ConversationPage() {
  const { conversationId } = Route.useParams()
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
    // Someone else's Conversation answers 404 every time
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })
  const followUp = useMutation({
    mutationFn: (data: QuestionData) =>
      ConversationsService.askFollowUp({
        path: { conversation_id: conversationId },
        body: data,
      }),
    onSuccess: ({ data: followed }) => {
      queryClient.setQueryData(["conversations", conversationId], followed)
    },
    onError: handleError.bind(showErrorToast),
  })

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
      {error && isNotFound(error) ? (
        <p className="py-12 text-center text-muted-foreground">
          Conversation not found
        </p>
      ) : conversation ? (
        <>
          <ol className="flex flex-col gap-4">
            {conversation.messages.map((message, index) => (
              <li
                key={index}
                className={
                  message.role === "question"
                    ? "mt-4 border-t pt-8 first:mt-0 first:border-t-0 first:pt-0"
                    : undefined
                }
              >
                <Message message={message} />
              </li>
            ))}
          </ol>
          <div className="border-t pt-8">
            <QuestionForm
              label="Follow-up question"
              placeholder="Ask something more about this"
              rows={2}
              pending={followUp.isPending}
              onAsk={followUp.mutateAsync}
            />
          </div>
        </>
      ) : error ? (
        <LoadFailed
          message="The Conversation could not be loaded."
          onRetry={() => refetch()}
        />
      ) : (
        <Skeleton className="h-64 w-full" />
      )}
    </div>
  )
}

function Message({ message }: { message: ConversationMessagePublic }) {
  if (message.role === "question") {
    return (
      <h2 className="text-xl font-semibold tracking-tight wrap-anywhere whitespace-pre-wrap">
        <span className="sr-only">You asked: </span>
        {message.content}
      </h2>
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
          <h3 className="text-sm font-medium text-muted-foreground">Sources</h3>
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
