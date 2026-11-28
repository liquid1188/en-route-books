// Temporary: reports what the saved GitHub token can do, as yes or no only. Removed after the check.
export async function onRequest({ env }) {
  const t = env.GITHUB_TOKEN || Object.values(env).find(v => typeof v === "string" && /^(github_pat_|ghp_)/.test(v));
  if (!t) return new Response("no token\n");
  const h = { Authorization: `Bearer ${t}`, Accept: "application/vnd.github+json", "User-Agent": "en-route-check" };
  const repo = await fetch("https://api.github.com/repos/liquid1188/en-route-books", { headers: h });
  const r = await repo.json().catch(() => ({}));
  const exp = repo.headers.get("github-authentication-token-expiration") || "none";
  return new Response(JSON.stringify({ repo: repo.status, canWriteFiles: !!(r.permissions && r.permissions.push), expires: exp }) + "\n");
}
