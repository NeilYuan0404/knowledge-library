import { useFormContext } from "react-hook-form"
import { z } from "zod"

import { Markdown } from "@/components/Documents/Markdown"
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"

// The same bounds the API holds a Document's title and Markdown to
export const documentFieldsSchema = z.object({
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

type DocumentFieldsData = z.infer<typeof documentFieldsSchema>

/** A Markdown Document's title, and its Markdown with a preview. */
export function DocumentFields() {
  const form = useFormContext<DocumentFieldsData>()
  const body = form.watch("body")

  return (
    <>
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
            <Tabs defaultValue="write" className="min-w-0">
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
                <div className="min-h-80 rounded-md border bg-card p-4">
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
    </>
  )
}
