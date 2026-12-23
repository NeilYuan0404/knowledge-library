import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type DocumentOriginal,
  type DocumentPublic,
  DocumentsService,
} from "@/client"
import { documentFieldsSchema } from "@/components/Documents/DocumentFields"
import { ACCEPTED_FILES } from "@/components/Documents/UploadDocumentForm"
import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const formSchema = z.object({
  title: documentFieldsSchema.shape.title,
  // No file keeps the current one
  file: z.instanceof(File).optional(),
})

type FormInput = z.input<typeof formSchema>
type FormData = z.output<typeof formSchema>

/**
 * Retitle an uploaded Document, or replace its file with another PDF or
 * .docx. Its content is never edited here.
 */
export function EditUploadForm({
  document,
  original,
}: {
  document: DocumentPublic
  original: DocumentOriginal
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormInput, unknown, FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { title: document.title, file: undefined },
  })

  const save = useMutation({
    mutationFn: async ({ title, file }: FormData) => {
      // File and title go in one request, so a refusal or a failed title
      // leaves the stored upload and its title as they were
      if (file) {
        return (
          await DocumentsService.replaceOriginal({
            path: { document_id: document.id },
            body: {
              file,
              title: title !== document.title ? title : undefined,
            },
          })
        ).data
      }
      if (title !== document.title) {
        return (
          await DocumentsService.changeDocument({
            path: { document_id: document.id },
            body: { title },
          })
        ).data
      }
      return document
    },
    onSuccess: (saved) => {
      showSuccessToast("Document saved")
      queryClient.setQueryData(["documents", saved.id], saved)
      queryClient.invalidateQueries({ queryKey: ["documents"] })
      navigate({
        to: "/documents/$documentId",
        params: { documentId: saved.id },
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit((data) => save.mutate(data))}
        className="flex max-w-xl flex-col gap-6"
      >
        <p className="text-sm text-muted-foreground">
          In <span className="text-foreground">{document.workspace_name}</span>,
          where it stays.
        </p>
        <FormField
          control={form.control}
          name="title"
          render={({ field }) => (
            <FormItem>
              <FormLabel>
                Title <span className="text-destructive">*</span>
              </FormLabel>
              <FormControl>
                <Input placeholder="Title" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="file"
          render={({ field: { onChange, value: _value, ...field } }) => (
            <FormItem>
              <FormLabel>Replace the file</FormLabel>
              <FormControl>
                <Input
                  type="file"
                  accept={ACCEPTED_FILES}
                  {...field}
                  onChange={(event) => onChange(event.target.files?.[0])}
                />
              </FormControl>
              <FormDescription className="min-w-0 break-words">
                {`Currently ${original.filename}. Choose a PDF or a .docx to replace it; the current file is not kept.`}
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />
        <div className="flex justify-end gap-2">
          <Button variant="outline" asChild disabled={save.isPending}>
            <Link
              to="/documents/$documentId"
              params={{ documentId: document.id }}
            >
              Cancel
            </Link>
          </Button>
          <LoadingButton type="submit" loading={save.isPending}>
            Save
          </LoadingButton>
        </div>
      </form>
    </Form>
  )
}
