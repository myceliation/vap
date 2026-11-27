import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1280, "height": 860}, color_scheme="light")
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://localhost:8765/index.html"); await pg.wait_for_timeout(8000)
        await pg.click("#mTier"); await pg.wait_for_timeout(1500)
        await pg.screenshot(path="/home/claude/decay/raw/tier.png")
        await pg.click("#list button"); await pg.wait_for_timeout(2500)
        await pg.screenshot(path="/home/claude/decay/raw/tiercard.png")
        pg2 = await b.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark")
        await pg2.goto("http://localhost:8765/index.html"); await pg2.wait_for_timeout(8000)
        await pg2.click("#mTier"); await pg2.click("#rand"); await pg2.wait_for_timeout(2500)
        await pg2.screenshot(path="/home/claude/decay/raw/phonecard.png")
        print(errs)
        await b.close()
asyncio.run(main())
