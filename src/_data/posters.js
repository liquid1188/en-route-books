// Which poster sizes YouTube has for the videos chosen by hand in videos.json. Checked while the site
// builds, so a poster shown large can use the sharp picture without the page asking for a file that is
// not there. If YouTube cannot be reached, every video simply keeps the standard poster.
import fs from "node:fs";

export default async function () {
  let items = [];
  try { items = JSON.parse(fs.readFileSync(new URL("./videos.json", import.meta.url), "utf8")).items || []; } catch { return {}; }
  const has = async (id, name) => {
    try {
      const r = await fetch(`https://i.ytimg.com/vi/${id}/${name}.jpg`, { method: "HEAD", signal: AbortSignal.timeout(6000) });
      return r.ok;
    } catch { return false; }
  };
  const out = {};
  await Promise.all(items.filter((v) => v && v.id).map(async (v) => {
    const [max, sd] = await Promise.all([has(v.id, "maxresdefault"), has(v.id, "sddefault")]);
    out[v.id] = { max, sd };
  }));
  return out;
}
