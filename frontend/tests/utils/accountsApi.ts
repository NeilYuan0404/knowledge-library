import { LoginService, UsersService } from "../../src/client"
import { client } from "../../src/client/client.gen"
import { firstSuperuser, firstSuperuserPassword } from "../config.ts"

client.setConfig({
  baseURL: `${process.env.VITE_API_URL}`,
})

// Accounts only exist because an Administrator created them, so tests create
// theirs the same way.
export const createUser = async ({
  email,
  password,
}: {
  email: string
  password: string
}) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const response = await UsersService.createUser({
    headers: { Authorization: `Bearer ${token.access_token}` },
    body: {
      email,
      password,
      full_name: "Test User",
    },
  })
  return response.data
}
