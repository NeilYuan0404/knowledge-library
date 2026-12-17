import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { FileText, MessageSquarePlus } from "lucide-react"

import { type ConversationMessagePublic, ConversationsService } from "@/client"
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
  const { data: conversation, error } = useQuery({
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
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div className="flex justify-end">
        <Button variant="outline" asChild>
          <Link to="/conversations">
            <MessageSquarePlus />
            New question
          </Link>
        </Button>
      </div>
      {error ? (
        <p className="py-12 text-center text-muted-foreground">
          {isNotFound(error)
            ? "Conversation not found"
            : "The Conversation could not be loaded."}
        </p>
      ) : !conversation ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <>
          <ol className="flex flex-col gap-6">
            {conversation.messages.map((message, index) => (
              <li key={index}>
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
        </>
      )}
    </div>
  )
}

function Message({ message }: { message: ConversationMessagePublic }) {
  if (message.role === "question") {
    return (
      <div className="ml-auto max-w-[85%] rounded-lg bg-muted px-4 py-3">
        <p className="sr-only">You asked</p>
        <p className="whitespace-pre-wrap">{message.content}</p>
      </div>
    )
  }
  return (
    <section aria-label="Answer" className="flex flex-col gap-3">
      {/* Plain text: the answer is the model's, not trusted markup */}
      <p className="whitespace-pre-wrap">{message.content}</p>
      {message.citations.length > 0 && (
        <div className="flex flex-col gap-1 border-t pt-3">
          <h2 className="text-sm font-medium text-muted-foreground">Sources</h2>
          <ul className="flex flex-col gap-1">
            {message.citations.map((citation) => (
              <li key={citation.document_id}>
                {/* By id, so it opens this very Document whatever its title;
                    one since deleted or unreadable opens as unavailable */}
                <Link
                  to="/documents/$documentId"
                  params={{ documentId: citation.document_id }}
                  className="inline-flex items-center gap-1.5 text-sm hover:underline"
                >
                  <FileText className="size-4 shrink-0" />
                  {citation.title}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
