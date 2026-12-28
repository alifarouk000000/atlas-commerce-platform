import { useCallback, useEffect, useState } from "react";

import { getStatus } from "./api.js";

const REFRESH_MS = 15000;
const NAMES = { database: "PostgreSQL", redis: "Redis", rabbitmq: "RabbitMQ" };

function headline(status, failed) {
  if (failed) return ["down", "The API is not responding"];
  if (!status) return ["wait", "Checking the platform"];
  if (!status.ready) return ["down", "A dependency is down"];
  return ["up", "All systems are working"];
}

export default function App() {
  const [status, setStatus] = useState(null);
  const [failed, setFailed] = useState(false);
  const [checkedAt, setCheckedAt] = useState(null);

  const refresh = useCallback(async () => {
    try {
      setStatus(await getStatus());
      setFailed(false);
    } catch {
      setFailed(true);
    }
    setCheckedAt(new Date());
  }, []);

  useEffect(() => {
    const first = setTimeout(refresh, 0);
    const timer = setInterval(refresh, REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [refresh]);

  const [state, text] = headline(status, failed);
  const dependencies = failed ? [] : Object.entries(status?.dependencies ?? {});

  return (
    <main>
      <p className="brand">Atlas Commerce</p>
      <h1 className={state} role="status">
        {text}
      </h1>
      <dl>
        <div>
          <dt>API version</dt>
          <dd>{failed ? "Unknown" : (status?.version ?? "…")}</dd>
        </div>
        {dependencies.map(([name, value]) => (
          <div key={name}>
            <dt>{NAMES[name] ?? name}</dt>
            <dd className={value === "ok" ? "up" : "down"}>
              {value === "ok" ? "Working" : "Unavailable"}
            </dd>
          </div>
        ))}
      </dl>
      <footer>
        <button type="button" onClick={refresh}>
          Check again
        </button>
        {checkedAt && <span>Checked at {checkedAt.toLocaleTimeString()}</span>}
      </footer>
    </main>
  );
}
