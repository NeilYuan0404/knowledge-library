import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import {
  DocumentFields,
  documentFieldsSchema,
} from "@/components/Documents/DocumentFields"
import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { useMyWorkspaces } from "@/hooks/useMyWorkspaces"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/documents/new")({
  component: PublishDocument,
  head: () => ({
    meta: [{ title: "Publish Document - Knowledge Library" }],
  }),
})

const formSchema = documentFieldsSchema.extend({
  workspace_id: z.string().min(1, { message: "Choose a Workspace" }),
})

type FormData = z.infer<typeof formSchema>

function PublishDocument() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // Anyone, an Administrator too, publishes only where they belong
  const workspaces = useMyWorkspaces()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Not onBlur: an error appearing as Publish is pressed would move the button
    // from under the pointer and lose the click
    mode: "onSubmit",
    defaultValues: { workspace_id: "", title: "", body: "" },
  })

  const publish = useMutation({
    mutationFn: (data: FormData) =>
      DocumentsService.publishDocument({ body: data }),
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
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Publish Document</h1>
        <p className="text-muted-foreground">
          Everyone in the Workspace can read it as soon as it is published
        </p>
      </div>
      {workspaces.isPending ? (
        <Skeleton className="h-64 w-full" />
      ) : workspaces.isError && !workspaces.data ? (
        <LoadFailed
          message="Workspaces could not be loaded."
          onRetry={() => workspaces.refetch()}
        />
      ) : !workspaces.data?.data.length ? (
        <p className="py-12 text-center text-muted-foreground">
          You belong to no Workspace yet, so there is nowhere to publish. An
          Administrator can add you to one.
        </p>
      ) : (
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((data) => publish.mutate(data))}
            className="flex flex-col gap-4"
          >
            <FormField
              control={form.control}
              name="workspace_id"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    Workspace <span className="text-destructive">*</span>
                  </FormLabel>
                  <Select value={field.value} onValueChange={field.onChange}>
                    <FormControl>
                      <SelectTrigger aria-label="Workspace" className="w-full">
                        <SelectValue placeholder="Choose a Workspace" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      {workspaces.data.data.map((workspace) => (
                        <SelectItem key={workspace.id} value={workspace.id}>
                          {workspace.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FormMessage />
                </FormItem>
              )}
            />
            <DocumentFields />
            <div className="flex justify-end gap-2">
              <Button variant="outline" asChild disabled={publish.isPending}>
                <Link to="/documents">Cancel</Link>
              </Button>
              <LoadingButton type="submit" loading={publish.isPending}>
                Publish
              </LoadingButton>
            </div>
          </form>
        </Form>
      )}
    </div>
  )
}
