import {
  ConversationsService,
  DocumentsService,
  LoginService,
  UsersService,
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

export const createUser = async ({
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
  const response = await UsersService.createUser({
    headers: await administratorHeaders(),
    body: {
      email,
      password,
      full_name: "Test User",
      is_active,
      is_administrator,
    },
  })
  return response.data
}

export const changeUser = async (
  userId: string,
  change: { is_active?: boolean; is_administrator?: boolean },
) => {
  await UsersService.updateUser({
    headers: await administratorHeaders(),
    path: { user_id: userId },
    body: change,
  })
}

// Enough later records to push `keep` past the first API page of 100.
export const createUsersPastFirstPage = async (keep: {
  email: string
  password: string
}) => {
  const user = await createUser(keep)
  const extras = 100
  const padded = []
  for (let i = 0; i < extras; i++) {
    padded.push(
      await createUser({
        email: `pad-${crypto.randomUUID()}@example.com`,
        password: keep.password,
      }),
    )
  }
  return { user, padded }
}

// Workspaces are an Administrator's to create and fill, so tests do it the
// same way.
export const createWorkspace = async (name: string, userIds: string[]) => {
  const headers = await administratorHeaders()
  const { data: workspace } = await WorkspacesService.createWorkspace({
    headers,
    body: { name },
  })
  for (const userId of userIds) {
    await WorkspacesService.addUserToWorkspace({
      headers,
      path: { workspace_id: workspace.id, user_id: userId },
    })
  }
  return workspace
}

export const removeFromWorkspace = async (
  workspaceId: string,
  userId: string,
) => {
  await WorkspacesService.removeUserFromWorkspace({
    headers: await administratorHeaders(),
    path: { workspace_id: workspaceId, user_id: userId },
  })
}

// A Document is published by a User who belongs to its Workspace, so
// tests sign in as that User to publish it.
export const publishDocuments = async (
  { email, password }: { email: string; password: string },
  documents: { workspace_id: string; title: string; body: string }[],
) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: { username: email, password },
  })
  const published = []
  for (const document of documents) {
    const { data } = await DocumentsService.publishDocument({
      headers: { Authorization: `Bearer ${token.access_token}` },
      body: document,
    })
    published.push(data)
  }
  return published
}

export const publishDocument = async (
  publisher: { email: string; password: string },
  document: { workspace_id: string; title: string; body: string },
) => (await publishDocuments(publisher, [document]))[0]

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

// Each question starts a Conversation of its own
export const askQuestions = async (
  { email, password }: { email: string; password: string },
  questions: string[],
) => {
  const { data: token } = await LoginService.loginAccessToken({
    body: { username: email, password },
  })
  const started = []
  for (const question of questions) {
    const { data } = await ConversationsService.startConversation({
      headers: { Authorization: `Bearer ${token.access_token}` },
      body: { question },
    })
    started.push(data)
  }
  return started
}
