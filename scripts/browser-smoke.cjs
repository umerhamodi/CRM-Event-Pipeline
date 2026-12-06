// Optional. Run the dashboard first; npm install --no-save playwright.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");

(async () => {
  const browser = await chromium.launch(process.env.CHROMIUM_BIN ?
    { executablePath: process.env.CHROMIUM_BIN, args: ["--no-sandbox"] } : {});
  const url = process.env.DASHBOARD_URL || "http://127.0.0.1:8000";
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1080},deviceScaleFactor:1});
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on("pageerror", (error)=>errors.push(String(error)));
    await page.goto(url);
    await page.getByText("Demo workspace ready",{exact:false}).waitFor();
    const metrics = () => Promise.all(["pipeline","win-rate","events","quarantine"].map(id=>page.locator("#"+id).innerText()));
    const before = await metrics();
    assert.deepEqual(before,["$2,000.00","50%","7","3"]);
    await page.getByRole("button",{name:"Replay both"}).click();
    await page.getByText("Replay A and B: 0 inserted",{exact:false}).waitFor();
    assert.deepEqual(await metrics(),before);
    assert.equal(await page.locator("#last-run .run-metric:nth-child(2) strong").textContent(),"8");
    await page.screenshot({path:path.resolve(__dirname,"../docs/dashboard.png"),fullPage:true});
    await page.getByRole("combobox",{name:"Filter by deal stage"}).selectOption("won");
    await page.waitForFunction(()=>document.querySelectorAll("#deals .stage").length===1);
    assert.deepEqual(await page.locator("#deals .stage").allTextContents(),["Won"]);
    const mobile = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
    mobile.setDefaultTimeout(6000);
    await mobile.goto(url);
    await mobile.getByText("Demo workspace ready",{exact:false}).waitFor();
    assert.equal(await mobile.evaluate(()=>document.documentElement.scrollWidth),390);
    await mobile.screenshot({path:path.resolve(__dirname,"../docs/dashboard-mobile.png"),fullPage:true});
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({browserCheck:"passed",before,afterReplay:before,duplicates:8,stageFilter:true,mobileHorizontalOverflow:false}));
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error); process.exitCode=1;});
