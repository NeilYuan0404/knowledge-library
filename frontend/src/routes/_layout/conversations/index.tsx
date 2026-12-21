import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"

import { ConversationsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import {
  type QuestionData,
  QuestionForm,
} from "@/components/Conversations/QuestionForm"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/conversations/")({
  component: Conversations,
  head: () => ({
    meta: [{ title: "Conversations - Knowledge Library" }],
  }),
})

const PAGE_SIZE = 100

function Conversations() {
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
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <div className="flex flex-col gap-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Ask a question</h1>
          <p className="text-muted-foreground">
            Answered only from the Documents you can read, each one it uses
            cited. Only you can see this Conversation.
          </p>
        </div>
        <QuestionForm
          label="Question"
          placeholder="How many days off do I get?"
          rows={4}
          pending={ask.isPending}
          onAsk={ask.mutateAsync}
        />
      </div>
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
  // The server sends at most a page at a time, so later pages load on demand
  const {
    data,
    error,
    refetch,
    hasNextPage,
    fetchNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["conversations"],
    queryFn: async ({ pageParam }) =>
      (
        await ConversationsService.readConversations({
          query: { skip: pageParam, limit: PAGE_SIZE },
        })
      ).data,
    initialPageParam: 0,
    getNextPageParam: (lastPage, pages) => {
      const loaded = pages.reduce((n, page) => n + page.data.length, 0)
      return loaded < lastPage.count && lastPage.data.length > 0
        ? loaded
        : undefined
    },
  })
  if (!data) {
    return error ? (
      <LoadFailed
        message="Your Conversations could not be loaded."
        onRetry={() => refetch()}
      />
    ) : (
      <Skeleton className="h-40 w-full" />
    )
  }
  const conversations = data.pages.flatMap((page) => page.data)
  if (conversations.length === 0) {
    return (
      <p className="text-muted-foreground py-6 text-center">
        You have not asked anything yet. Your Conversations will appear here.
      </p>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <ul className="divide-y rounded-lg border bg-card">
        {conversations.map((conversation) => (
          <li key={conversation.id} className="flex flex-col px-4 py-3">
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
        ))}
      </ul>
      {hasNextPage && (
        <LoadingButton
          variant="outline"
          className="self-center"
          loading={isFetchingNextPage}
          onClick={() => fetchNextPage()}
        >
          Show more Conversations
        </LoadingButton>
      )}
    </div>
  )
}
