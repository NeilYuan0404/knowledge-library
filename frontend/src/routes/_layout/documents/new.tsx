import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"
import type { WorkspacePublic } from "@/client"
import { DocumentsService } from "@/client"
import { LoadFailed } from "@/components/Common/LoadFailed"
import {
  DocumentFields,
  documentFieldsSchema,
} from "@/components/Documents/DocumentFields"
import { UploadDocumentForm } from "@/components/Documents/UploadDocumentForm"
import { WorkspaceField } from "@/components/Documents/WorkspaceField"
import { Button } from "@/components/ui/button"
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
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
  // Anyone, an Administrator too, publishes only where they belong
  const workspaces = useMyWorkspaces()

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
        <Tabs defaultValue="markdown">
          <TabsList>
            <TabsTrigger value="markdown">Write in the library</TabsTrigger>
            <TabsTrigger value="upload">Upload PDF or .docx</TabsTrigger>
          </TabsList>
          <TabsContent value="markdown" className="pt-2">
            <MarkdownForm workspaces={workspaces.data.data} />
          </TabsContent>
          <TabsContent value="upload" className="pt-2">
            <UploadDocumentForm workspaces={workspaces.data.data} />
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}

function MarkdownForm({ workspaces }: { workspaces: WorkspacePublic[] }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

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
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit((data) => publish.mutate(data))}
        className="flex flex-col gap-4"
      >
        <WorkspaceField workspaces={workspaces} />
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
  )
}
