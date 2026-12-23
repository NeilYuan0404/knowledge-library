import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { DocumentsService, type WorkspacePublic } from "@/client"
import { documentFieldsSchema } from "@/components/Documents/DocumentFields"
import { WorkspaceField } from "@/components/Documents/WorkspaceField"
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

// The server decides by the file's content and holds it to its size limit,
// naming both when it refuses; here a file only has to be chosen
const formSchema = z.object({
  workspace_id: z.string().min(1, { message: "Choose a Workspace" }),
  title: documentFieldsSchema.shape.title,
  file: z.instanceof(File, { message: "Choose a PDF or .docx file" }),
})

// What the file picker offers; the server still decides by content
export const ACCEPTED_FILES =
  ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"

type FormInput = z.input<typeof formSchema>
type FormData = z.output<typeof formSchema>

/** Publish a PDF or .docx, as it is, under a title of the User's choosing. */
export function UploadDocumentForm({
  workspaces,
}: {
  workspaces: WorkspacePublic[]
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormInput, unknown, FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { workspace_id: "", title: "", file: undefined },
  })

  const upload = useMutation({
    mutationFn: (data: FormData) =>
      DocumentsService.uploadDocument({ body: data }),
    onSuccess: ({ data: document }) => {
      showSuccessToast("Document published")
      queryClient.invalidateQueries({ queryKey: ["documents"] })
      navigate({
        to: "/documents/$documentId",
        params: { documentId: document.id },
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit((data) => upload.mutate(data))}
        className="flex max-w-xl flex-col gap-6"
      >
        <WorkspaceField workspaces={workspaces} />
        <FormField
          control={form.control}
          name="file"
          render={({ field: { onChange, value: _value, ...field } }) => (
            <FormItem>
              <FormLabel>
                File <span className="text-destructive">*</span>
              </FormLabel>
              <FormControl>
                <Input
                  type="file"
                  accept={ACCEPTED_FILES}
                  {...field}
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    onChange(file)
                    // Suggest the file's name as the title, until one is typed
                    if (file && !form.getValues("title").trim()) {
                      form.setValue("title", file.name.replace(/\.[^.]+$/, ""))
                    }
                  }}
                />
              </FormControl>
              <FormDescription>
                A PDF or a .docx; readers open it exactly as uploaded
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />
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
        <div className="flex justify-end gap-2">
          <Button variant="outline" asChild disabled={upload.isPending}>
            <Link to="/documents">Cancel</Link>
          </Button>
          <LoadingButton type="submit" loading={upload.isPending}>
            Upload
          </LoadingButton>
        </div>
      </form>
    </Form>
  )
}
