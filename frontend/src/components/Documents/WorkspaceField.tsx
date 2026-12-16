import { useFormContext } from "react-hook-form"

import type { WorkspacePublic } from "@/client"
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

/** The Workspace a new Document is published into, of those one belongs to. */
export function WorkspaceField({
  workspaces,
}: {
  workspaces: WorkspacePublic[]
}) {
  const form = useFormContext<{ workspace_id: string }>()

  return (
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
              {workspaces.map((workspace) => (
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
  )
}
