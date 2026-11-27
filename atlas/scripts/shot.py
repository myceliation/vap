import asyncio, sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, vw, vh, scheme in [("desk", 1280, 820, "light"), ("phone", 390, 844, "dark")]:
            pg = await b.new_page(viewport={"width": vw, "height": vh}, color_scheme=scheme)
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
            await pg.goto("http://localhost:8765/index.html")
            await pg.wait_for_timeout(9000)
            await pg.screenshot(path=f"/home/claude/decay/raw/{name}.png", full_page=False)
            if name == "desk":
                await pg.click("#rand"); await pg.wait_for_timeout(2500)
                await pg.screenshot(path="/home/claude/decay/raw/desk2.png")
            print(name, errs[:5])
        await b.close()
asyncio.run(main())
