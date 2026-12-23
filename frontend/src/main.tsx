import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query"
import { createRouter, RouterProvider } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { StrictMode } from "react"
import ReactDOM from "react-dom/client"
import { client } from "./client/client.gen"
import { ThemeProvider } from "./components/theme-provider"
import { Toaster } from "./components/ui/sonner"
import "./index.css"
import { routeTree } from "./routeTree.gen"
import { isNotFound } from "./utils/isNotFound"

client.setConfig({
  baseURL: import.meta.env.VITE_API_URL ?? "",
  auth: () => localStorage.getItem("access_token") || "",
})

// A 401 means the session is over (signed out, invalid, or the User was
// disabled). Every API call, including route guards that bypass React Query,
// returns to sign-in; the full page load also drops every cached query.
// Home fires several of these calls together, and React Query retries
// each one. Assigning location on every 401 aborts the sign-in load already
// in flight and leaves a blank document, so navigate once.
let returningToSignIn = false
client.instance.interceptors.response.use(undefined, (error) => {
  // One sent before Log Out says nothing of whoever has signed in since
  const token = localStorage.getItem("access_token")
  const isEarlierSession =
    token && error.config?.headers.Authorization !== `Bearer ${token}`
  if (
    error instanceof AxiosError &&
    error.response?.status === 401 &&
    !isEarlierSession
  ) {
    localStorage.removeItem("access_token")
    if (!returningToSignIn && window.location.pathname !== "/login") {
      returningToSignIn = true
      window.location.href = "/login"
    }
  }
  return Promise.reject(error)
})

// A 403 means the User is still signed in but is no longer (or never was)
// an Administrator: refresh who they are and leave the Administrator pages.
const handleForbidden = (error: Error) => {
  if (error instanceof AxiosError && error.response?.status === 403) {
    queryClient.invalidateQueries({ queryKey: ["currentUser"] })
    router.navigate({ to: "/" })
  }
}
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Once is enough for a passing failure, before the User is offered a
      // retry of their own. What is not found stays so.
      retry: (failureCount, error) => !isNotFound(error) && failureCount < 1,
    },
  },
  queryCache: new QueryCache({ onError: handleForbidden }),
  mutationCache: new MutationCache({ onError: handleForbidden }),
})

const router = createRouter({ routeTree })
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider defaultTheme="dark" storageKey="vite-ui-theme">
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
        <Toaster richColors closeButton />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
)
