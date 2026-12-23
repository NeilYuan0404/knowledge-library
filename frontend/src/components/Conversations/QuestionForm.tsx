import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"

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

const formSchema = z.object({
  question: z
    .string()
    .trim()
    .min(1, { message: "Ask a question" })
    .max(4000, { message: "A question can be at most 4000 characters" }),
})

export type QuestionData = z.infer<typeof formSchema>

/** A question to ask, whether it starts a Conversation or follows one up. */
export function QuestionForm({
  label,
  placeholder,
  rows,
  pending,
  onAsk,
}: {
  label: string
  placeholder: string
  rows: number
  pending: boolean
  /** Resolves once the question is answered, so the form can be cleared */
  onAsk: (data: QuestionData) => Promise<unknown>
}) {
  const form = useForm<QuestionData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { question: "" },
  })

  return (
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit(async (data) => {
          try {
            await onAsk(data)
            form.reset()
          } catch {
            // The question is kept so it can be asked again; the caller
            // reports the error
          }
        })}
        className="flex flex-col gap-4"
      >
        <FormField
          control={form.control}
          name="question"
          render={({ field }) => (
            <FormItem>
              <FormLabel>{label}</FormLabel>
              <FormControl>
                <Textarea
                  rows={rows}
                  placeholder={placeholder}
                  disabled={pending}
                  className="max-h-80 border-primary/60 shadow-[0_0_10px] shadow-primary/25 dark:border-primary/60"
                  {...field}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <div className="flex justify-end">
          <LoadingButton type="submit" loading={pending}>
            Ask
          </LoadingButton>
        </div>
      </form>
    </Form>
  )
}
