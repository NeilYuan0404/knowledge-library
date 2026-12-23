import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { ConversationsService, type UserPublic } from "@/client"
import useCustomToast from "./useCustomToast"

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
    scope: { id: "currentConversation" },
    mutationFn: (conversationId: string | null) =>
      ConversationsService.saveCurrentConversation({
        body: { conversation_id: conversationId },
      }),
    retry: 1,
    // It stays open here all the same
    onError: () =>
      showErrorToast("The current Conversation could not be saved."),
  })

  const makeCurrent = async (conversationId: string | null) => {
    // An answer can arrive once its User has logged out, and someone else
    // has signed in
    const signedIn = queryClient.getQueryData<UserPublic>(["currentUser"])
    if (signedIn?.id !== userId) return
    // One still loading must not replace the one just chosen
    await queryClient.cancelQueries({ queryKey })
    queryClient.setQueryData(queryKey, conversationId)
    save.mutate(conversationId)
  }

  return { current, makeCurrent }
}
