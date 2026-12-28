async function getJson(path, allowedStatuses = [200]) {
  const response = await fetch(path, { signal: AbortSignal.timeout(8000) });
  if (!allowedStatuses.includes(response.status)) {
    throw new Error(`${path} returned ${response.status}`);
  }
  return response.json();
}

export async function getStatus() {
  const [version, readiness] = await Promise.all([
    getJson("/api/version"),
    // 503 still carries the list of dependencies that are down
    getJson("/api/health/ready", [200, 503]),
  ]);
  return {
    version: version.version,
    ready: readiness.status === "ready",
    dependencies: readiness.dependencies ?? {},
  };
}
