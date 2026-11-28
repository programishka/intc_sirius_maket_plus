import type { Session } from "./model";

export async function requestSession(action: "me" | "login" | "logout", init?: RequestInit): Promise<Session> {
  let response: Response;
  try {
    response = await fetch(`/api/auth/${action}`, {
      cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(10000), ...init,
    });
  } catch {
    throw new Error("Не удалось связаться с сервером. Попробуйте ещё раз.");
  }
  if (response.ok) return response.json();
  if (response.status === 401) throw new Error("Неверный логин или пароль.");
  if (response.status === 403) throw new Error("Сессия изменилась. Повторите запрос.");
  throw new Error("Сервис входа недоступен. Попробуйте ещё раз.");
}
