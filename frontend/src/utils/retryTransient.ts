import { isAxiosError } from "axios"

/** Retries, with backoff and jitter, only a failure that may pass by itself. */
export const retryTransient = {
  retry: (failureCount: number, error: Error) => {
    if (failureCount >= 3 || !isAxiosError(error)) return false
    const status = error.response?.status
    return (
      status === undefined ||
      status === 429 ||
      status === 502 ||
      status === 503 ||
      status === 504
    )
  },
  retryDelay: (attempt: number) => 1000 * 2 ** attempt + Math.random() * 250,
}
