import {
  DocumentsService,
  EmployeesService,
  LoginService,
  WorkspacesService,
} from "../../src/client"
import { client } from "../../src/client/client.gen"
import { firstAdministrator, firstAdministratorPassword } from "../config.ts"

client.setConfig({
  baseURL: `${process.env.VITE_API_URL}`,
})

// Accounts only exist because an Administrator created them, so tests create
// theirs the same way. One token is enough for a whole file: each extra login
// holds a database connection while the password is checked.
let administratorToken: string | undefined

const administratorHeaders = async () => {
  if (!administratorToken) {
    const { data: token } = await LoginService.loginAccessToken({
      body: {
        username: firstAdministrator,
        password: firstAdministratorPassword,
      },
    })
    administratorToken = token.access_token
  }
  return { Authorization: `Bearer ${administratorToken}` }
}

export const createEmployee = async ({
  email,
  password,
  is_active = true,
  is_administrator = false,
}: {
  email: string
  password: string
  is_active?: boolean
  is_administrator?: boolean
}) => {
  const response = await EmployeesService.createEmployee({
    headers: await administratorHeaders(),
    body: {
      email,
      password,
      full_name: "Test Employee",
      is_active,
      is_administrator,
    },
  })
  return response.data
}

export const changeEmployee = async (
  employeeId: string,
  change: { is_active?: boolean; is_administrator?: boolean },
) => {
  await EmployeesService.updateEmployee({
    headers: await administratorHeaders(),
    path: { employee_id: employeeId },
    body: change,
  })
}

// Enough later records to push `keep` past the first API page of 100.
export const createEmployeesPastFirstPage = async (keep: {
  email: string
  password: string
}) => {
  const employee = await createEmployee(keep)
  const extras = 100
  const padded = []
  for (let i = 0; i < extras; i++) {
    padded.push(
      await createEmployee({
        email: `pad-${crypto.randomUUID()}@example.com`,
        password: keep.password,
      }),
    )
  }
  return { employee, padded }
}

// Workspaces are an Administrator's to create and fill, so tests do it the
// same way.
export const createWorkspace = async (name: string, employeeIds: string[]) => {
  const headers = await administratorHeaders()
  const { data: workspace } = await WorkspacesService.createWorkspace({
    headers,
    body: { name },
  })
  for (const employeeId of employeeIds) {
    await WorkspacesService.addEmployeeToWorkspace({
      headers,
      path: { workspace_id: workspace.id, employee_id: employeeId },
    })
  }
  return workspace
}

export const removeFromWorkspace = async (
  workspaceId: string,
  employeeId: string,
) => {
  await WorkspacesService.removeEmployeeFromWorkspace({
    headers: await administratorHeaders(),
    path: { workspace_id: workspaceId, employee_id: employeeId },
  })
}

// A Document is published by an Employee who belongs to its Workspace, so
// tests sign in as that Employee to publish it.
export const publishDocument = async (
  { email, password }: { email: string; password: string },
  document: { workspace_id: string; title: string; body: string },
) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: { username: email, password },
  })
  const { data: published } = await DocumentsService.publishDocument({
    headers: { Authorization: `Bearer ${token.access_token}` },
    body: document,
  })
  return published
}

export const uploadDocument = async (
  { email, password }: { email: string; password: string },
  document: { workspace_id: string; title: string; file: File },
) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: { username: email, password },
  })
  const { data: uploaded } = await DocumentsService.uploadDocument({
    headers: { Authorization: `Bearer ${token.access_token}` },
    body: document,
  })
  return uploaded
}
