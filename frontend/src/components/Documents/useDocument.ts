import { useQuery } from "@tanstack/react-query"

import { DocumentsService } from "@/client"

/** A Document as the current User may read it. */
export function useDocument(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId],
    queryFn: async () =>
      (
        await DocumentsService.readDocument({
          path: { document_id: documentId },
        })
      ).data,
  })
}
