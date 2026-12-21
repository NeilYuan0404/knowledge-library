import { useSuspenseInfiniteQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { MessagesSquare } from "lucide-react"
import { Suspense } from "react"

import { ConversationsService } from "@/client"
import { AskQuestion } from "@/components/Conversations/AskQuestion"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/conversations/")({
  component: Conversations,
  head: () => ({
    meta: [{ title: "Conversations - Knowledge Library" }],
  }),
})

const PAGE_SIZE = 100

function Conversations() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <AskQuestion />
      <section
        aria-labelledby="your-conversations"
        className="flex flex-col gap-3"
      >
        <h2 id="your-conversations" className="text-lg font-semibold">
          Your Conversations
        </h2>
        <Suspense fallback={<Skeleton className="h-40 w-full" />}>
          <ConversationList />
        </Suspense>
      </section>
    </div>
  )
}

function ConversationList() {
  // The server sends at most a page at a time, so later pages load on demand
  const { data, hasNextPage, fetchNextPage, isFetchingNextPage } =
    useSuspenseInfiniteQuery({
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
      <ul className="flex flex-col divide-y rounded-md border">
        {conversations.map((conversation) => (
          <li key={conversation.id}>
            <Link
              to="/conversations/$conversationId"
              params={{ conversationId: conversation.id }}
              className="flex items-center gap-3 px-4 py-3 hover:bg-muted"
            >
              <MessagesSquare className="size-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 truncate">
                {conversation.title}
              </span>
              {conversation.created_at && (
                <span className="shrink-0 text-sm text-muted-foreground">
                  {new Date(conversation.created_at).toLocaleDateString()}
                </span>
              )}
            </Link>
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
