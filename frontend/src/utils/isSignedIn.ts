import type { QueryClient } from "@tanstack/react-query"

import type { UserPublic } from "@/client"

/**
 * Whether this User is still the one signed in. What they asked for can arrive
 * once they have logged out, and someone else has signed in.
 */
export const isSignedIn = (queryClient: QueryClient, userId: string) =>
  queryClient.getQueryData<UserPublic>(["currentUser"])?.id === userId
