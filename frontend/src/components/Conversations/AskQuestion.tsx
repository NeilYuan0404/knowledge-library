import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import { ConversationsService } from "@/client"
import { PageHeader } from "@/components/Common/PageHeader"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { type QuestionData, QuestionForm } from "./QuestionForm"

/** The page heading and form that start a Conversation and then open it. */
export function AskQuestion() {
  const navigate = useNavigate()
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
      navigate({
        to: "/conversations/$conversationId",
        params: { conversationId: conversation.id },
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Ask a question"
        description="Answered only from the Documents you can read, each one it uses cited. Only you can see this Conversation."
      />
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
