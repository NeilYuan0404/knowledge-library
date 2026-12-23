import { useMutation, useQueryClient } from "@tanstack/react-query"
import { History } from "lucide-react"
import { useRef, useState } from "react"

import { ConversationsService } from "@/client"
import { IconControl } from "@/components/Common/IconControl"
import { LoadFailed } from "@/components/Common/LoadFailed"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useCurrentConversation } from "@/hooks/useCurrentConversation"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { isSignedIn } from "@/utils/isSignedIn"
import { ConversationContent } from "./ConversationContent"
import { ConversationHistory } from "./ConversationHistory"
import { type QuestionData, QuestionForm } from "./QuestionForm"

interface ConversationPanelProps {
  userId: string
  /** Whether the panel is open; it always reopens out of history */
  open: boolean
}

/**
 * What the Conversation panel holds: the User's current Conversation, or a
 * form to start one, and their earlier Conversations. Where it sits is up to
 * `PanelLayout`.
 */
export function ConversationPanel({ userId, open }: ConversationPanelProps) {
  const { current, makeCurrent } = useCurrentConversation(userId)
  const conversationId = current.data
  const [inHistory, setInHistory] = useState(false)
  if (!open && inHistory) setInHistory(false)
  const historyControl = useRef<HTMLButtonElement>(null)

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between gap-4 px-4 py-3 md:px-6">
        <h2 className="text-xl heading">
          {inHistory ? "Your Conversations" : "Conversation"}
        </h2>
        <div className="flex items-center gap-2">
          {(conversationId || inHistory) && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                makeCurrent(null)
                setInHistory(false)
              }}
            >
              New question
            </Button>
          )}
          <IconControl
            ref={historyControl}
            icon={History}
            name="History"
            aria-expanded={inHistory}
            onClick={() => setInHistory(!inHistory)}
            className="aria-expanded:bg-primary/10 aria-expanded:text-primary"
          />
        </div>
      </header>
      {inHistory && (
        <PanelView>
          <ConversationHistory
            currentId={conversationId}
            onChoose={(id) => {
              // Even the one shown already, whose save may have failed
              makeCurrent(id)
              setInHistory(false)
              // What was chosen goes away with the list
              historyControl.current?.focus()
            }}
          />
        </PanelView>
      )}
      {/* Only hidden by history, so that a question being typed or answered is
          kept. By id, so nothing typed or pending in one moves to another. */}
      <PanelView key={conversationId} hidden={inHistory}>
        {conversationId ? (
          <ConversationContent
            userId={userId}
            conversationId={conversationId}
          />
        ) : conversationId === null ? (
          <StartConversation userId={userId} onStarted={makeCurrent} />
        ) : current.isError ? (
          <LoadFailed
            message="The Conversation could not be loaded."
            onRetry={() => current.refetch()}
          />
        ) : (
          <Skeleton className="h-64 w-full" />
        )}
      </PanelView>
    </div>
  )
}

/** One of the panel's views, each scrolled on its own below the header. */
function PanelView(props: { hidden?: boolean; children: React.ReactNode }) {
  return (
    <div
      className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pt-3 pb-4 md:px-6 md:pb-6"
      {...props}
    />
  )
}

function StartConversation({
  userId,
  onStarted,
}: {
  userId: string
  onStarted: (conversationId: string) => void
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const ask = useMutation({
    mutationFn: (data: QuestionData) =>
      ConversationsService.startConversation({ body: data }),
    onSuccess: ({ data: conversation }) => {
      if (!isSignedIn(queryClient, userId)) return
      queryClient.setQueryData(["conversations", conversation.id], conversation)
      queryClient.invalidateQueries({
        queryKey: ["conversations"],
        exact: true,
      })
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
        onAsk={(data) =>
          // Unlike the above, not called once another Conversation has been
          // chosen in place of this form: that one stays current
          ask.mutateAsync(data, {
            onSuccess: ({ data: conversation }) => onStarted(conversation.id),
          })
        }
      />
    </div>
  )
}
