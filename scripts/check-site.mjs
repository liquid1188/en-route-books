// Behaviour checks against the built site: search, catalog filters, reading list, menus, redirects, and
// sideways scroll on phones. Build first (npx @11ty/eleventy), then run: node scripts/check-site.mjs
// Needs Google Chrome installed (Playwright drives the system Chrome).
import { chromium } from "playwright";
import http from "http"; import fs from "fs"; import path from "path";
const TOTAL = JSON.parse(fs.readFileSync(new URL("../src/_data/books.json", import.meta.url), "utf8")).length;   // the catalog grows hourly, so counts are read, not written in
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../_site");
const mime = {".html":"text/html; charset=utf-8",".css":"text/css",".js":"text/javascript",".json":"application/json",".png":"image/png",".jpg":"image/jpeg",".svg":"image/svg+xml",".xml":"application/xml",".txt":"text/plain"};
const server = http.createServer((req,res)=>{ let p=decodeURIComponent(req.url.split("?")[0]); let f=path.join(root,p); if(fs.existsSync(f)&&fs.statSync(f).isDirectory()) f=path.join(f,"index.html"); if(!fs.existsSync(f)){ f=path.join(root,"404.html"); res.writeHead(404,{"content-type":"text/html"}); fs.createReadStream(f).pipe(res); return;} res.writeHead(200,{"content-type":mime[path.extname(f)]||"application/octet-stream"}); fs.createReadStream(f).pipe(res); });
await new Promise(r=>server.listen(0,r)); const O=`http://localhost:${server.address().port}`;
const browser = await chromium.launch({ channel:"chrome", args:["--no-sandbox"] });
const out=[]; const ok=(name,cond,extra="")=>{ out.push(`${cond?"PASS":"FAIL"}  ${name}${extra?"  ["+extra+"]":""}`); };
const mk = async (w,h,mobile=false)=>{ const ctx=await browser.newContext({viewport:{width:w,height:h},isMobile:mobile,hasTouch:mobile,deviceScaleFactor:mobile?2:1}); await ctx.route(/youtube|ytimg|spreaker|googleapis|gstatic|list-manage/, r=>r.abort()); const page=await ctx.newPage(); const errs=[]; page.on("pageerror",e=>errs.push(String(e))); page.on("console",m=>{ if(m.type()==="error" && !/net::ERR|Failed to load resource/.test(m.text())) errs.push(m.text()); }); return {ctx,page,errs}; };

{ // desktop
  const {ctx,page,errs}=await mk(1440,900);
  await page.goto(O+"/",{waitUntil:"domcontentloaded"});
  // header search
  await page.keyboard.press("/"); await page.keyboard.type("aquinas"); await page.waitForSelector("#qs-panel:not([hidden]) .qs-row",{timeout:8000});
  const rows=await page.locator("#qs-panel .qs-row").count(); ok("typeahead shows rows", rows>=3, rows+" rows");
  await page.fill("#qs-input","aquinus"); await page.waitForTimeout(300);
  ok("typo is corrected", /aquinas/i.test(await page.locator("#qs-panel").innerText()), (await page.locator("#qs-panel .qs-note").innerText().catch(()=>"no note")));
  await page.fill("#qs-input","likoudis"); await page.waitForTimeout(300);
  ok("author suggestions", await page.locator("#qs-panel .qs-row.person").count()>=1);
  await page.keyboard.press("Escape");
  // dropdown
  await page.hover(".nav-list > li:first-child > .nav-top"); await page.waitForTimeout(350);
  ok("books menu opens on hover", await page.locator("#sub-books").evaluate(e=>getComputedStyle(e).visibility)==="visible");
  await page.mouse.move(700,600); await page.waitForTimeout(300);
  // a menu label opens its menu and never leaves the page
  await page.click('.nav-top[aria-controls="sub-about"]'); await page.waitForTimeout(250);
  ok("About label opens the menu without leaving the page", /\/$/.test(new URL(page.url()).pathname) && new URL(page.url()).pathname==="/" && await page.locator('.nav-top[aria-controls="sub-about"]').getAttribute("aria-expanded")==="true" && await page.locator("#sub-about a").first().isVisible());
  ok("the About page is the first link in its menu", (await page.locator("#sub-about a").first().getAttribute("href"))==="/about/");
  await page.keyboard.press("Escape"); await page.mouse.move(700,600); await page.waitForTimeout(250);
  // hero stage
  const st0=await page.locator("[data-stage-title]").innerText(); const tone0=await page.locator("[data-stage]").evaluate(e=>e.style.getPropertyValue("--tone"));
  await page.locator(".stage-pick").nth(2).click(); await page.waitForTimeout(1300);
  const st1=await page.locator("[data-stage-title]").innerText(); const tone1=await page.locator("[data-stage]").evaluate(e=>e.style.getPropertyValue("--tone"));
  ok("stage switches book and colour", st1!==st0 && tone1!==tone0 && /\/books\//.test(await page.locator(".stage-cover").getAttribute("href")), st0+" -> "+st1);
  ok("stage stays on the homepage", new URL(page.url()).pathname==="/");
  // videos are YouTube's own player (one tap plays on a phone), loaded only when the reader gets near
  const ytf=page.locator(".talks .yt iframe");
  ok("videos use the real player, loaded lazily", await ytf.count()===3 && await ytf.first().getAttribute("loading")==="lazy" && /youtube-nocookie\.com\/embed\//.test(await ytf.first().getAttribute("src")) && await page.locator("a.yt[data-yt]").count()===0);
  // spine peek + reshuffle
  const sp=page.locator(".spine").nth(5); await sp.scrollIntoViewIfNeeded(); await sp.hover(); await page.waitForTimeout(400);
  ok("spine peek shows", await page.locator(".spine-peek").isVisible());
  const first=await page.locator(".spine").first().getAttribute("href"); await page.click("[data-reshuffle]"); await page.waitForTimeout(900);
  ok("shelf reshuffles", (await page.locator(".spine").first().getAttribute("href"))!==first, (await page.locator(".spine").count())+" spines");
  // rails
  const rail=page.locator("[data-rail]").first(); await rail.scrollIntoViewIfNeeded(); const nx=rail.locator(".rail-nav.next");
  ok("rail next visible", await nx.isVisible()); await nx.click(); await page.waitForTimeout(700);
  ok("rail scrolled", await rail.locator(".rail-track").evaluate(e=>e.scrollLeft)>100);
  ok("no page errors on home", errs.length===0, errs.join(" | ")); errs.length=0;

  // catalog
  await page.goto(O+"/books/?subject=Philosophy&format=p",{waitUntil:"domcontentloaded"}); await page.waitForSelector(".catalog.ready");
  const c1=await page.locator("#count").innerText(); ok("catalog reads filters from the address", new RegExp(`of ${TOTAL}`).test(c1), c1);
  ok("chips shown", await page.locator(".chip[data-f]").count()===2);
  await page.fill("#q","aquinas"); await page.waitForTimeout(400);
  const c2=await page.locator("#count").innerText(); ok("search narrows", parseInt(c2)<parseInt(c1), c2);
  ok("sort switches to best match", await page.locator("#sort").inputValue()==="rel");
  ok("address updated", /q=aquinas/.test(page.url()) && /subject=Philosophy/.test(page.url()), page.url().split("?")[1]);
  await page.click('[data-view="list"]'); await page.waitForTimeout(200);
  ok("list view", await page.locator("#results.as-list .row").count()>0);
  await page.click('[data-view="grid"]');
  await page.click(".chip.clear"); await page.waitForTimeout(300);
  ok("clear all resets", new RegExp(`^${TOTAL} titles`).test(await page.locator("#count").innerText()), await page.locator("#count").innerText());
  await page.check('[data-facet="more"] input[value="award"]'); await page.waitForTimeout(300);
  ok("award filter", new RegExp(`^1[0-9] titles? of ${TOTAL}`).test(await page.locator("#count").innerText()), await page.locator("#count").innerText());
  await page.uncheck('[data-facet="more"] input[value="award"]');
  await page.fill("#q","zzzzqqq"); await page.waitForTimeout(300);
  ok("empty state", await page.locator(".empty").isVisible());
  await page.fill("#q",""); await page.waitForTimeout(300);
  await page.click("[data-more]"); await page.waitForTimeout(300);
  ok("show more adds cards", await page.locator("#results .book").count()===96);
  await page.goto(O+"/books/?author=ronda-chervin",{waitUntil:"domcontentloaded"}); await page.waitForSelector(".catalog.ready");
  ok("author filter", /Author: /.test(await page.locator(".active-chips").innerText()), await page.locator("#count").innerText());
  ok("no page errors on catalog", errs.length===0, errs.join(" | ")); errs.length=0;

  // book page: save, list, expand
  await page.goto(O+"/books/tohisface/",{waitUntil:"domcontentloaded"});
  await page.click("[data-save]"); await page.waitForTimeout(300);
  ok("save toggles", await page.locator("[data-save]").getAttribute("aria-pressed")==="true");
  ok("badge shows 1", (await page.locator("[data-list-count]").innerText())==="1");
  ok("toast visible", await page.locator(".toast.on").isVisible());
  const more=page.locator('[data-expand="about-book"]'); if (await more.count() && await more.isVisible()) { await more.click(); ok("description expands", await more.getAttribute("aria-expanded")==="true"); }
  const rv=page.locator('[data-reveal="praise"]'); if (await rv.count()) { const n0=await page.locator("#praise blockquote:visible").count(); await rv.click(); ok("all praise revealed", await page.locator("#praise blockquote:visible").count()>n0); }
  await page.evaluate(()=>window.scrollTo(0,2400)); await page.waitForTimeout(500);
  ok("buy bar slides in", await page.locator(".buybar.on").isVisible());
  await page.goto(O+"/books/culture/",{waitUntil:"domcontentloaded"}); await page.waitForTimeout(300);
  ok("recently viewed shows", await page.locator("[data-recent]").isVisible());
  await page.goto(O+"/series/your-faith-has-saved-you/",{waitUntil:"domcontentloaded"});
  await page.click("[data-save-all]"); await page.waitForTimeout(700);
  ok("save all adds the set", (await page.locator("[data-list-count]").innerText())==="4", await page.locator("[data-list-count]").innerText());
  const t0=await page.locator(".cflow-title").innerText(); await page.click(".cflow-nav.next"); await page.waitForTimeout(700);
  ok("cover flow advances", (await page.locator(".cflow-card.is-cur").getAttribute("data-i"))==="1" , t0);
  await page.goto(O+"/list/",{waitUntil:"domcontentloaded"}); await page.waitForTimeout(300);
  ok("list page lists 4", await page.locator(".saved li").count()===4);
  await page.locator(".saved li").first().locator('[data-q="1"]').click(); await page.locator(".saved li").first().locator('[data-q="1"]').click();
  ok("copies and shipping update", (await page.locator("[data-list-copies]").innerText())==="6" && (await page.locator("[data-list-ship]").innerText())==="$12", (await page.locator("[data-list-copies]").innerText())+" / "+(await page.locator("[data-list-ship]").innerText()));
  const href=await page.locator("[data-list-order]").getAttribute("href"); ok("order email drafted", /^mailto:contactus@enroutebooksandmedia\.com\?subject=/.test(href) && /3%20%C3%97%20To%20His%20Face/.test(href));
  await page.locator(".saved li").nth(1).locator("[data-remove]").click(); ok("remove works", await page.locator(".saved li").count()===3);
  await page.goto(O+"/list/?add=culture.2,seatofwisdom",{waitUntil:"domcontentloaded"}); await page.waitForTimeout(900);
  ok("shared list link adds books", await page.locator(".saved li").count()===5 && !/add=/.test(page.url()), (await page.locator(".saved li").count())+" items");
  // authors filter
  await page.goto(O+"/authors/",{waitUntil:"domcontentloaded"}); await page.fill("#af","chervin"); await page.waitForTimeout(200);
  ok("author directory filter", await page.locator(".authors a:visible").count()>=1 && await page.locator(".authors a:visible").count()<6, (await page.locator(".authors a:visible").count())+" visible");
  await page.fill("#af",""); await page.waitForTimeout(200);
  ok("directory shows one letter at a time", await page.locator(".az-group:visible").count()===1, (await page.locator(".az-group:visible").count())+" groups");
  await page.click('.az a[data-letter="K"]'); await page.waitForTimeout(150);
  ok("letter tab switches the group", await page.locator(".az-group:visible h3").innerText()==="K");
  await page.click('.az a[data-letter="*"]'); await page.waitForTimeout(150);
  ok("All shows every letter", await page.locator(".az-group:visible").count()>20);
  ok("book counts are written out", /\d+ books?$/.test((await page.locator(".authors a:visible .ct").first().innerText()).trim()));
  // institutions calculator
  await page.goto(O+"/institutions/",{waitUntil:"domcontentloaded"}); await page.fill("#ship-n","30"); await page.waitForTimeout(100);
  ok("shipping lookup", (await page.locator("[data-ship-out]").innerText())==="$35", await page.locator("[data-ship-out]").innerText());
  // contact prefill
  await page.goto(O+"/contact/?topic=buy&book=engaged",{waitUntil:"domcontentloaded"}); await page.waitForTimeout(900);
  ok("contact prefill names the book", (await page.locator('select[name="topic"]').inputValue())==="buy" && /Today We Became Engaged/.test(await page.locator("textarea").inputValue()), await page.locator("textarea").inputValue());
  // rebuilt pages from the old site
  await page.goto(O+"/ai-policy/",{waitUntil:"domcontentloaded"});
  ok("AI policy is a page on this site", /Artificial Intelligence Usage Policy/.test(await page.locator("h1").innerText()) && await page.locator(".doc-toc a").count()>=5);
  await page.goto(O+"/aiusagepolicy/",{waitUntil:"load"}); await page.waitForURL(/\/ai-policy\/$/,{timeout:5000}).catch(()=>{});
  ok("old AI policy address redirects here", /\/ai-policy\/$/.test(page.url()), page.url());
  await page.goto(O+"/submissions/",{waitUntil:"domcontentloaded"});
  ok("no link on For Authors leaves for an old-site page", await page.locator('main a[href^="http"][href*="enroutebooksandmedia.com"]:not([href*="wp-content"])').count()===0);
  // manuscript form: an upload box only when uploads are switched on (Web3Forms paid plan); otherwise it fills in an email
  if (await page.locator("#ms-file").count()) {
    await page.setInputFiles("#ms-file",{name:"notes.txt",mimeType:"text/plain",buffer:Buffer.from("x")}); await page.waitForTimeout(150);
    ok("manuscript form refuses a non-Word file", /not a Word document/.test(await page.locator("[data-ms-status]").innerText()));
    await page.setInputFiles("#ms-file",{name:"my-book.docx",mimeType:"application/vnd.openxmlformats-officedocument.wordprocessingml.document",buffer:Buffer.alloc(40000)}); await page.waitForTimeout(150);
    ok("manuscript form accepts a Word file", /my-book\.docx \(39 KB\)/.test(await page.locator("[data-drop-name]").innerText()), await page.locator("[data-drop-name]").innerText());
    await page.setInputFiles("#ms-file",{name:"big.docx",mimeType:"application/vnd.openxmlformats-officedocument.wordprocessingml.document",buffer:Buffer.alloc(6*1048576)}); await page.waitForTimeout(150);
    ok("manuscript form explains the size limit", /more than this form can carry/.test(await page.locator("[data-ms-status]").innerText()));
  } else {
    ok("manuscript form fills in an email to attach the file", await page.locator('form.ms-form[action^="mailto:"]').count()===1 && /Attach your manuscript/.test(await page.locator(".ms-form").innerText()));
  }
  // chaplet
  await page.goto(O+"/divine-mercy-chaplet/",{waitUntil:"domcontentloaded"});
  await page.click("[data-next]"); ok("chaplet begins", /Opening prayer/.test(await page.locator("[data-prayer-name]").innerText()));
  for (let k=0;k<4;k++) await page.click("[data-next]");
  ok("chaplet advances to the Creed", /Creed/.test(await page.locator("[data-prayer-name]").innerText()), await page.locator("[data-prayer-name]").innerText());
  await page.locator('[data-bead="d3b4"]').click();
  ok("tapping a bead jumps to it", /Decade 3 of 5, bead 4 of 10/.test(await page.locator("[data-prayer-count]").innerText()), await page.locator("[data-prayer-count]").innerText());
  ok("chaplet has 62 steps", await page.locator("[data-prayer-list] li").count()===62, (await page.locator("[data-prayer-list] li").count())+"");
  // legacy redirect + 404 guess
  await page.goto(O+"/tohisface/",{waitUntil:"load"}); await page.waitForURL(/\/books\/tohisface\/$/,{timeout:5000}).catch(()=>{});
  ok("legacy address redirects", /\/books\/tohisface\/$/.test(page.url()), page.url());
  await page.goto(O+"/tohisfac/",{waitUntil:"domcontentloaded"}); await page.waitForTimeout(900);
  ok("404 guesses the book", /To His Face/.test(await page.locator("[data-guess]").innerText().catch(()=>"")));
  ok("no page errors (rest)", errs.length===0, errs.join(" | "));
  await ctx.close();
}
{ // phone
  const {ctx,page,errs}=await mk(390,844,true);
  await page.goto(O+"/",{waitUntil:"domcontentloaded"});
  await page.click(".menu-btn"); await page.waitForTimeout(250);
  ok("mobile menu opens", await page.locator(".nav").isVisible());
  await page.click('.nav-top[aria-controls="sub-about"]'); await page.waitForTimeout(200);
  ok("mobile: tapping About opens its menu and stays put", await page.locator("#sub-about").isVisible() && new URL(page.url()).pathname==="/");
  await page.click('.nav-top[aria-controls="sub-books"]'); await page.waitForTimeout(200);
  ok("mobile submenu opens", await page.locator("#sub-books").isVisible() && !(await page.locator("#sub-about").isVisible()));
  await page.click(".menu-btn"); await page.click(".search-btn"); await page.waitForTimeout(250);
  ok("mobile search opens", await page.locator("#qs-input").isVisible());
  await page.fill("#qs-input","mary"); await page.waitForSelector("#qs-panel:not([hidden]) .qs-row");
  const sw=await page.evaluate(()=>document.documentElement.scrollWidth); ok("no sideways scroll on home", sw<=390, "scrollWidth "+sw);
  await page.keyboard.press("Escape"); await page.click(".search-btn").catch(()=>{}); await page.waitForTimeout(200);
  const spine=page.locator(".spine").nth(2); await spine.scrollIntoViewIfNeeded(); await spine.tap(); await page.waitForTimeout(300);
  ok("mobile: first tap on a spine shows its cover and a link", new URL(page.url()).pathname==="/" && await page.locator(".spine-peek.touch a").isVisible());
  await page.goto(O+"/books/",{waitUntil:"domcontentloaded"}); await page.waitForSelector(".catalog.ready");
  await page.click(".filters-open"); await page.waitForTimeout(350);
  ok("filter drawer opens", await page.locator(".filters").evaluate(e=>getComputedStyle(e).visibility)==="visible");
  await page.check('[data-facet="subject"] input[value="Poetry"]'); await page.click(".filters-close"); await page.waitForTimeout(350);
  ok("drawer filter applies", new RegExp(`^[0-9]+ titles of ${TOTAL}`).test(await page.locator("#count").innerText()), await page.locator("#count").innerText());
  for (const u of ["/books/","/books/tohisface/","/authors/","/authors/james-keating/","/series/your-faith-has-saved-you/","/collections/","/about/","/submissions/","/institutions/","/media/","/radio/","/contact/","/list/","/free/","/new/","/awards/","/category/philosophy/","/series/","/ai-policy/","/divine-mercy-chaplet/","/academic/","/privacy/","/audio/marrying-the-rosary/","/courses/the-new-media-and-religious-life/","/books/storyofhacs/","/books/10steps/","/authors/mary-kloska/"]) {
    await page.goto(O+u,{waitUntil:"domcontentloaded"}); await page.waitForTimeout(250);
    const w=await page.evaluate(()=>document.documentElement.scrollWidth); if (w>390) { const who=await page.evaluate(()=>{ const out=[]; for (const el of document.querySelectorAll("body *")) { const r=el.getBoundingClientRect(); if (r.right>392 && r.width>0 && getComputedStyle(el).position!=="fixed") { out.push(el.tagName+"."+String(el.className).slice(0,40)+" "+Math.round(r.right)); if(out.length>4) break; } } return out; }); ok("no sideways scroll "+u, false, "scrollWidth "+w+" :: "+who.join(" ; ")); } else ok("no sideways scroll "+u, true);
  }
  ok("no page errors on phone", errs.length===0, errs.join(" | "));
  await ctx.close();
}
console.log(out.join("\n")); const failed=out.filter(x=>x.startsWith("FAIL")).length; console.log(failed+" failures of "+out.length);
await browser.close(); server.close(); process.exit(failed?1:0);
