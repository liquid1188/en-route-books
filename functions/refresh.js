// /refresh : a page Sebastian can open to bring WordPress changes over now, and the address a backup timer calls
// every hour in case GitHub skips its own hourly run. Starts the "Catalog sync" workflow on GitHub.
// Needs two settings in the Cloudflare Pages project (Settings, Variables and Secrets):
//   GITHUB_TOKEN  a fine-grained token for liquid1188/en-route-books with Actions: Read and write
//   REFRESH_KEY   a passphrase; the page and the timer must send it
const REPO = "liquid1188/en-route-books";
const WF = "catalog-sync.yml";
const gh = (env, path, init = {}) => fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WF}${path}`, {
  ...init, headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "en-route-refresh", ...(init.headers || {}) } });

const page = (msg, key = "") => new Response(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Update the website</title><body style="font:18px/1.5 system-ui;max-width:34rem;margin:3rem auto;padding:0 1rem;color:#13293d">
<h1 style="font-weight:600">Update the website</h1><p>${msg}</p>
<form method="post"><input type="hidden" name="key" value="${key.replace(/"/g, "")}">
<button style="font:inherit;padding:.7rem 1.4rem;background:#13293d;color:#fff;border:0;border-radius:6px">Bring my WordPress changes over now</button></form>
<p style="color:#556">Changes appear on the site about five minutes after you press the button.</p></body>`, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });

export async function onRequest({ request, env }) {
  const url = new URL(request.url);
  let key = url.searchParams.get("key") || "";
  if (request.method === "POST") { const f = await request.formData().catch(() => null); key = (f && f.get("key")) || key; }
  if (!env.GITHUB_TOKEN || !env.REFRESH_KEY) return page("This button is not set up yet.");
  if (key !== env.REFRESH_KEY) return new Response("Not found", { status: 404 });
  const auto = url.searchParams.get("auto") === "1";
  if (request.method !== "POST" && !auto) return page("Press the button after you finish editing in WordPress.", key);
  // skip if a run is already going or started in the last 10 minutes
  const runs = await gh(env, "/runs?per_page=3").then(r => r.json()).catch(() => ({}));
  const recent = (runs.workflow_runs || []).find(r => r.status !== "completed" || Date.now() - Date.parse(r.created_at) < 10 * 60e3);
  if (recent) return auto ? new Response("already running\n") : page("An update is already running. Your changes will appear in a few minutes.", key);
  const r = await gh(env, "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main" }) });
  const ok = r.status === 204;
  return auto ? new Response(ok ? "started\n" : `failed ${r.status}\n`, { status: ok ? 200 : 502 })
              : page(ok ? "Done. Your changes will appear on the site in about five minutes." : "Something went wrong. Please let Andrew know.", key);
}
