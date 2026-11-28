"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "ready" | "offline";

const labels: Record<Status, string> = {
  checking: "Проверяем соединение",
  ready: "Сервис доступен",
  offline: "Сервис недоступен",
};
const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const endpoint = new URL("/api/health/", baseUrl).href;

export function Connection() {
  const [status, setStatus] = useState<Status>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    const timeout = window.setTimeout(() => controller.abort(), 8000);

    async function checkConnection() {
      try {
        const response = await fetch(endpoint, {
          cache: "no-store",
          signal: controller.signal,
        });
        const ready = response.ok && (await response.json()).status === "ok";
        if (mounted) setStatus(ready ? "ready" : "offline");
      } catch {
        if (mounted) setStatus("offline");
      } finally {
        window.clearTimeout(timeout);
      }
    }

    void checkConnection();
    return () => {
      mounted = false;
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [attempt]);

  return (
    <section className="connection" aria-labelledby="connection-title">
      <h2 id="connection-title">Соединение с API</h2>
      <div className="connection-row">
        <p className="status" data-state={status} role="status">
          <span className="light" aria-hidden="true" />
          {labels[status]}
        </p>
        <button
          type="button"
          disabled={status === "checking"}
          onClick={() => {
            setStatus("checking");
            setAttempt((value) => value + 1);
          }}
        >
          Проверить снова
        </button>
      </div>
      <a className="endpoint" href={endpoint}>
        GET /api/health/ <span aria-hidden="true">↗</span>
      </a>
    </section>
  );
}
