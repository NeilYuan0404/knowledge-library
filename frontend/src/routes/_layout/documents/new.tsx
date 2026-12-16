import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { DocumentsService, WorkspacesService } from "@/client"
import { Markdown } from "@/components/Documents/Markdown"
import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/documents/new")({
  component: PublishDocument,
  head: () => ({
    meta: [{ title: "Publish Document - Knowledge Library" }],
  }),
})

const formSchema = z.object({
  workspace_id: z.string().min(1, { message: "Choose a Workspace" }),
  title: z
    .string()
    .trim()
    .min(1, { message: "Title is required" })
    .max(255, { message: "Title must be at most 255 characters" }),
  body: z
    .string()
    .min(1, { message: "Write the Document in Markdown" })
    .max(100_000, { message: "Markdown must be at most 100,000 characters" }),
})

type FormData = z.infer<typeof formSchema>

function PublishDocument() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // Anyone, an Administrator too, publishes only where they belong
  const workspaces = useQuery({
    queryKey: ["workspaces", "mine"],
    queryFn: async () =>
      (
        await WorkspacesService.readMyWorkspaces({
          query: { skip: 0, limit: 100 },
        })
      ).data,
  })

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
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

  const body = form.watch("body")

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
            <FormField
              control={form.control}
              name="title"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    Title <span className="text-destructive">*</span>
                  </FormLabel>
                  <FormControl>
                    <Input placeholder="Title" {...field} required />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="body"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    Markdown <span className="text-destructive">*</span>
                  </FormLabel>
                  <Tabs defaultValue="write">
                    <TabsList>
                      <TabsTrigger value="write">Write</TabsTrigger>
                      <TabsTrigger value="preview">Preview</TabsTrigger>
                    </TabsList>
                    <TabsContent value="write">
                      <FormControl>
                        <Textarea
                          placeholder="# Heading"
                          className="min-h-80 font-mono"
                          {...field}
                        />
                      </FormControl>
                    </TabsContent>
                    <TabsContent value="preview">
                      <div className="min-h-80 rounded-md border p-4">
                        {body ? (
                          <Markdown>{body}</Markdown>
                        ) : (
                          <p className="text-muted-foreground">
                            Nothing to preview yet
                          </p>
                        )}
                      </div>
                    </TabsContent>
                  </Tabs>
                  <FormMessage />
                </FormItem>
              )}
            />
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
