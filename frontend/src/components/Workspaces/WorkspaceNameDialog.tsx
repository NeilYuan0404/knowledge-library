import { zodResolver } from "@hookform/resolvers/zod"
import type { ReactNode } from "react"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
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

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Name is required" })
    .max(255, { message: "Name must be at most 255 characters" }),
})

export type WorkspaceNameFormData = z.infer<typeof formSchema>

interface WorkspaceNameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  trigger?: ReactNode
  title: string
  description: string
  initialName: string
  pending: boolean
  onSubmit: (data: WorkspaceNameFormData) => void
}

/** The one form for naming a Workspace, whether it is new or renamed. */
const WorkspaceNameDialog = ({
  open,
  onOpenChange,
  trigger,
  title,
  description,
  initialName,
  pending,
  onSubmit,
}: WorkspaceNameDialogProps) => {
  const form = useForm<WorkspaceNameFormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: { name: initialName },
  })

  // Each opening starts from the current name, not what was typed last time
  useEffect(() => {
    if (open) form.reset({ name: initialName })
  }, [open, initialName, form])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {trigger}
      <DialogContent className="sm:max-w-md">
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>{title}</DialogTitle>
              <DialogDescription>{description}</DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Name <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input
                        placeholder="Workspace name"
                        type="text"
                        {...field}
                        required
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={pending}>
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={pending}>
                Save
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default WorkspaceNameDialog
