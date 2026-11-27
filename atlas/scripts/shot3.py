import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1280, "height": 900}, color_scheme="light")
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://localhost:8765/index.html"); await pg.wait_for_timeout(8000)
        await pg.fill("#q", "nevele"); await pg.wait_for_timeout(1200)
        await pg.click("#list button"); await pg.wait_for_timeout(2500)
        await pg.screenshot(path="/home/claude/decay/raw/cur.png")
        await pg.fill("#q", ""); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('#conds').scrollIntoView()"); await pg.wait_for_timeout(500)
        await pg.screenshot(path="/home/claude/decay/raw/conds.png")
        print(errs)
        await b.close()
asyncio.run(main())
