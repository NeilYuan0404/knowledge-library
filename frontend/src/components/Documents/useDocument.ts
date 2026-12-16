import { useQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"

import { DocumentsService } from "@/client"

export const isNotFound = (error: Error) =>
  error instanceof AxiosError && error.response?.status === 404

/** A Document as the current Employee may read it. */
export function useDocument(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId],
    queryFn: async () =>
      (
        await DocumentsService.readDocument({
          path: { document_id: documentId },
        })
      ).data,
    // A Document one cannot read answers 404 every time; asking again is pointless
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })
}
