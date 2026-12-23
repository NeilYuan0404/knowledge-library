import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { ConversationsService } from "@/client"
import { isSignedIn } from "@/utils/isSignedIn"
import { retryTransient } from "@/utils/retryTransient"
import useCustomToast from "./useCustomToast"

interface Save {
  conversationId: string | null
  /** Whose choice it is: by the time it is sent, someone else may be signed in */
  token: string
}

/**
 * Which Conversation the User is in, or null for none, as their account keeps
 * it. Another computer's change shows after a refresh or signing in again, so
 * it never replaces what they are reading.
 */
export function useCurrentConversation(userId: string) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const queryKey = ["currentConversation", userId]

  const current = useQuery({
    queryKey,
    queryFn: async () =>
      (await ConversationsService.readCurrentConversation()).data
        .conversation_id,
    staleTime: Number.POSITIVE_INFINITY,
  })

  const save = useMutation({
    // One at a time, so the last chosen is the last saved
    scope: { id: `currentConversation-${userId}` },
    meta: { outlivesLogOut: true },
    mutationFn: ({ conversationId, token }: Save) =>
      ConversationsService.saveCurrentConversation({
        auth: token,
        body: { conversation_id: conversationId },
      }),
    ...retryTransient,
    // It stays open here all the same
    onError: () => {
      if (!isSignedIn(queryClient, userId)) return
      showErrorToast("The current Conversation could not be saved.")
    },
  })

  const makeCurrent = async (conversationId: string | null) => {
    const token = localStorage.getItem("access_token")
    if (!isSignedIn(queryClient, userId) || !token) return
    // One still loading must not replace the one just chosen
    await queryClient.cancelQueries({ queryKey })
    queryClient.setQueryData(queryKey, conversationId)
    save.mutate({ conversationId, token })
  }

  return { current, makeCurrent }
}
