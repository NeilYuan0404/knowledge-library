import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { ConversationsService } from "@/client"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import { Textarea } from "@/components/ui/textarea"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/conversations/")({
  component: AskQuestion,
  head: () => ({
    meta: [{ title: "Ask a question - Knowledge Library" }],
  }),
})

const formSchema = z.object({
  question: z
    .string()
    .trim()
    .min(1, { message: "Ask a question" })
    .max(4000, { message: "A question can be at most 4000 characters" }),
})

type FormData = z.infer<typeof formSchema>

function AskQuestion() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { question: "" },
  })

  const ask = useMutation({
    mutationFn: (data: FormData) =>
      ConversationsService.startConversation({ body: data }),
    onSuccess: ({ data: conversation }) => {
      queryClient.setQueryData(["conversations", conversation.id], conversation)
      navigate({
        to: "/conversations/$conversationId",
        params: { conversationId: conversation.id },
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Ask a question</h1>
        <p className="text-muted-foreground">
          Answered only from the Documents you can read, each one it uses cited.
          Only you can see this Conversation.
        </p>
      </div>
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit((data) => ask.mutate(data))}
          className="flex flex-col gap-4"
        >
          <FormField
            control={form.control}
            name="question"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Question</FormLabel>
                <FormControl>
                  <Textarea
                    rows={4}
                    placeholder="How many days off do I get?"
                    disabled={ask.isPending}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <div className="flex justify-end">
            <LoadingButton type="submit" loading={ask.isPending}>
              Ask
            </LoadingButton>
          </div>
        </form>
      </Form>
    </div>
  )
}
