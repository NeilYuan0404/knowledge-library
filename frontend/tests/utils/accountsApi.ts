import { EmployeesService, LoginService } from "../../src/client"
import { client } from "../../src/client/client.gen"
import { firstAdministrator, firstAdministratorPassword } from "../config.ts"

client.setConfig({
  baseURL: `${process.env.VITE_API_URL}`,
})

// Accounts only exist because an Administrator created them, so tests create
// theirs the same way.
export const createEmployee = async ({
  email,
  password,
}: {
  email: string
  password: string
}) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: {
      username: firstAdministrator,
      password: firstAdministratorPassword,
    },
  })
  const response = await EmployeesService.createEmployee({
    headers: { Authorization: `Bearer ${token.access_token}` },
    body: {
      email,
      password,
      full_name: "Test Employee",
    },
  })
  return response.data
}
