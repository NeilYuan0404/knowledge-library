import { AxiosError } from "axios"

export const isNotFound = (error: Error) =>
  error instanceof AxiosError && error.response?.status === 404
