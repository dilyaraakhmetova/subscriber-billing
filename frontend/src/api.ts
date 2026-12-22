export type Subscriber = {
  id: number;
  name: string;
  phone: string;
  balance: string;
};

export type Operation = {
  id: number;
  type: "top_up" | "charge";
  amount: string;
  description: string;
  created_at: string;
  balance_after: string;
};

export type OperationPage = {
  items: Operation[];
  next_cursor: number | null;
};

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("Не удалось связаться с сервисом. Проверьте соединение и повторите запрос.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message = body?.detail;
    throw new ApiError(response.status, typeof message === "string" ? message : `Ошибка сервиса (${response.status}).`);
  }
  return response.json();
}

function post<T>(path: string, body: object, key?: string) {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (key) headers["Idempotency-Key"] = key;
  return request<T>(path, { method: "POST", headers, body: JSON.stringify(body) });
}

export const billing = {
  byId: (id: string | number) => request<Subscriber>(`/subscribers/${encodeURIComponent(id)}`),
  byPhone: (phone: string) => request<Subscriber>(`/subscribers?${new URLSearchParams({ phone })}`),
  create: (name: string, phone: string) => post<Subscriber>("/subscribers", { name, phone }),
  history: (id: number, cursor?: number) => {
    const params = new URLSearchParams({ limit: "5" });
    if (cursor !== undefined) params.set("before_id", String(cursor));
    return request<OperationPage>(`/subscribers/${id}/operations?${params}`);
  },
  apply: (id: number, type: Operation["type"], amount: string, description: string, key: string) =>
    type === "top_up"
      ? post<Operation>(`/subscribers/${id}/top-up`, { amount }, key)
      : post<Operation>(`/subscribers/${id}/charge`, { amount, description }, key),
};
