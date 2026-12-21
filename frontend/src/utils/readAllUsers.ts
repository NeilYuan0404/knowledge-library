import { UsersService } from "@/client"
import { readAllPages } from "@/utils/readAllPages"

/** Every User in the Organization, not only the first page. */
export async function readAllUsers() {
  return readAllPages(async (skip, limit) => {
    const { data: page } = await UsersService.readUsers({
      query: { skip, limit },
    })
    return page
  })
}
