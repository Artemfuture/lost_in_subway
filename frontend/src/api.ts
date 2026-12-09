import type { Portal } from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export function makeApi(portal: Portal) {
  return async function api<T>(
    path: string,
    options: RequestInit = {},
  ): Promise<T> {
    let response: Response;
    try {
      response = await fetch("/api" + path, {
        ...options,
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-App-Client": portal,
          ...options.headers,
        },
        signal: options.signal ?? AbortSignal.timeout(20000),
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError")
        throw error;
      throw new ApiError(
        0,
        "Не удалось связаться с сервисом. Проверьте соединение и повторите действие. Введённые данные сохранены в форме.",
      );
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 && !path.includes("/auth/"))
        window.dispatchEvent(new Event("session-expired:" + portal));
      throw new ApiError(
        response.status,
        typeof body.detail === "string"
          ? body.detail
          : "Не удалось выполнить действие. Повторите попытку.",
      );
    }
    return body as T;
  };
}
export function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Не удалось выполнить действие";
}
export function json(method: string, body: unknown, key?: string): RequestInit {
  return {
    method,
    body: JSON.stringify(body),
    headers: key ? { "Idempotency-Key": key } : undefined,
  };
}
export function commandKey(
  ref: { current: { payload: string; key: string } | null },
  payload: unknown,
) {
  const hash = JSON.stringify(payload);
  if (!ref.current || ref.current.payload !== hash)
    ref.current = { payload: hash, key: crypto.randomUUID() };
  return ref.current.key;
}
