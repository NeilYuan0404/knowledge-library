import { useInfiniteQuery } from "@tanstack/react-query"

import { CenteredMessage } from "@/components/Common/CenteredMessage"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import { LIST_PAGE_SIZE } from "@/utils/readAllPages"

interface PagedListProps<T> {
  /** What the list holds, such as "Documents" */
  name: string
  queryKey: string[]
  readPage: (
    skip: number,
    limit: number,
  ) => Promise<{ data: T[]; count: number }>
  failedMessage: string
  emptyMessage: string
  renderItem: (item: T) => React.ReactNode
}

/**
 * A list read a page at a time: the server sends at most one at once, so
 * later pages load on demand.
 */
export function PagedList<T>({
  name,
  queryKey,
  readPage,
  failedMessage,
  emptyMessage,
  renderItem,
}: PagedListProps<T>) {
  const {
    data,
    isPending,
    refetch,
    hasNextPage,
    fetchNextPage,
    isFetchingNextPage,
    isFetchNextPageError,
  } = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam }) => readPage(pageParam, LIST_PAGE_SIZE),
    initialPageParam: 0,
    getNextPageParam: (lastPage, pages) => {
      const loaded = pages.reduce((n, page) => n + page.data.length, 0)
      return loaded < lastPage.count && lastPage.data.length > 0
        ? loaded
        : undefined
    },
  })

  if (isPending) return <Skeleton className="h-40 w-full" />
  if (!data) {
    return <LoadFailed message={failedMessage} onRetry={() => refetch()} />
  }
  const items = data.pages.flatMap((page) => page.data)
  if (items.length === 0) {
    return <CenteredMessage>{emptyMessage}</CenteredMessage>
  }
  // While the later page is tried again, show that it is loading instead
  const moreFailed = isFetchNextPageError && !isFetchingNextPage
  return (
    <div className="flex flex-col gap-4">
      <ul className="divide-y rounded-lg border bg-card">
        {items.map(renderItem)}
      </ul>
      {moreFailed && (
        <LoadFailed
          message={`More ${name} could not be loaded.`}
          onRetry={() => fetchNextPage()}
        />
      )}
      {hasNextPage && !moreFailed && (
        <LoadingButton
          variant="outline"
          className="self-center"
          loading={isFetchingNextPage}
          onClick={() => fetchNextPage()}
        >
          Show more {name}
        </LoadingButton>
      )}
    </div>
  )
}
