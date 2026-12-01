@echo off
setlocal EnableExtensions
rem ==========================================================================
rem  push_to_github.bat  -  publish this folder to github.com/myceliation/vap
rem  and turn on GitHub Pages at https://myceliation.github.io/vap/
rem
rem  First run: installs Git and the GitHub CLI if missing (via winget), opens
rem  a browser once so you can log in to GitHub, creates the repo, pushes, and
rem  enables Pages. Later runs: commits whatever changed and pushes.
rem  Raw OPRA files in data\raw\ are never uploaded (see .gitignore).
rem  Map data goes to separate repositories (atlas-data, atlas-data-<region>), each
rem  its own Pages site with its own 1 GB allowance, as one commit that replaces
rem  the last one, so no history piles up.
rem ==========================================================================
set "OWNER=myceliation"
set "REPO=vap"
cd /d "%~dp0"
title Publishing %OWNER%/%REPO%

rem ---- tools ---------------------------------------------------------------
where git >nul 2>&1 || (
  echo Git not found. Installing Git for Windows...
  winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
  set "PATH=%PATH%;%ProgramFiles%\Git\cmd"
)
where gh >nul 2>&1 || (
  echo GitHub CLI not found. Installing it...
  winget install --id GitHub.cli -e --source winget --accept-package-agreements --accept-source-agreements
  set "PATH=%PATH%;%ProgramFiles%\GitHub CLI"
)
where git >nul 2>&1 || (echo Git still isn't on PATH. Close this window and run the script again. & goto :fail)
where gh  >nul 2>&1 || (echo GitHub CLI still isn't on PATH. Close this window and run the script again. & goto :fail)

rem ---- login (once) --------------------------------------------------------
gh auth status --hostname github.com >nul 2>&1 || (
  echo.
  echo A browser window will open. Log in to GitHub as %OWNER% and paste the code shown here.
  gh auth login --hostname github.com --git-protocol https --web --scopes workflow || goto :fail
)
rem The monthly atlas rebuild lives in .github\workflows; GitHub refuses that file
rem unless the login also has the "workflow" permission. Ask for it once.
gh auth status --hostname github.com 2>&1 | findstr /i "workflow" >nul || (
  echo.
  echo GitHub needs one more permission so the monthly rebuild file can be uploaded.
  echo A browser window will open. Approve it and paste the code shown here.
  gh auth refresh --hostname github.com --scopes workflow || goto :fail
)
gh auth setup-git >nul 2>&1

rem ---- repo housekeeping ---------------------------------------------------
set "HERE=%CD:\=/%"
git config --global --get-all safe.directory | findstr /x /c:"%HERE%" >nul 2>&1 || git config --global --add safe.directory "%HERE%"
if not exist ".git" git init -b main
if exist ".git\index.lock" del /f /q ".git\index.lock"
git config core.fileMode false
git config core.autocrlf false
for /f "delims=" %%L in ('gh api user --jq .login') do set "GHLOGIN=%%L"
for /f "delims=" %%I in ('gh api user --jq .id') do set "GHID=%%I"
git config user.name  >nul 2>&1 || git config user.name "%GHLOGIN%"
git config user.email >nul 2>&1 || git config user.email "%GHID%+%GHLOGIN%@users.noreply.github.com"
git branch -M main

rem ---- retired files: the old atlas workflow, and the /vap/atlas/ copy of the page (the atlas is the main page now)
if exist ".github\workflows\atlas.yml" del /f /q ".github\workflows\atlas.yml"
if not exist "data\raw\_retired" mkdir "data\raw\_retired"
if exist "atlas\index.html" move /y "atlas\index.html" "data\raw\_retired\atlas_index.html" >nul
if exist "atlas\guide.html" move /y "atlas\guide.html" "data\raw\_retired\atlas_guide.html" >nul
rem the site publisher (a copy is kept in atlas\publish so it can be edited outside .github)
if not exist ".github\workflows" mkdir ".github\workflows"
copy /y "atlas\publish\pages.yml" ".github\workflows\pages.yml" >nul
copy /y "atlas\publish\offline.yml" ".github\workflows\offline.yml" >nul
copy /y "atlas\publish\reports.yml" ".github\workflows\reports.yml" >nul
if not exist ".github\ISSUE_TEMPLATE" mkdir ".github\ISSUE_TEMPLATE"
copy /y "atlas\publish\ISSUE_TEMPLATE\*.yml" ".github\ISSUE_TEMPLATE\" >nul

rem ---- commit --------------------------------------------------------------
git add -A
git diff --cached --quiet && (echo Nothing new to commit.) || (
  git commit -q -m "Update archive (%DATE%)" || goto :fail
  echo Committed changes.
)

rem ---- create the GitHub repo if needed and push ---------------------------
gh repo view %OWNER%/%REPO% >nul 2>&1 || (
  echo Creating github.com/%OWNER%/%REPO% ...
  gh repo create %OWNER%/%REPO% --public --description "Archived NJ vacant and abandoned property records from OPRA requests 2025-26 and other abandoned places, on a map" || goto :fail
)
git remote get-url origin >nul 2>&1 || git remote add origin https://github.com/%OWNER%/%REPO%.git
git remote set-url origin https://github.com/%OWNER%/%REPO%.git
rem ---- map data: separate repositories, published before the page that reads them
call :pubdata "atlas\data" "atlas-data" core || goto :fail
if exist "atlas\regions" for /d %%R in ("atlas\regions\*") do call :pubdata "%%R" "atlas-data-%%~nxR" || goto :fail
git push origin --delete atlas-data >nul 2>&1
rem ---- signing key for the Android app (once): stored as repository secrets, never committed
if exist "data\raw\_keys\android_keystore.b64" (
  gh secret list --repo %OWNER%/%REPO% 2>nul | findstr /b "ANDROID_KEYSTORE_B64" >nul || (
    echo Storing the Android app signing key as a GitHub secret...
    gh secret set ANDROID_KEYSTORE_B64 --repo %OWNER%/%REPO% < "data\raw\_keys\android_keystore.b64" || goto :fail
    gh secret set ANDROID_KEYSTORE_PASS --repo %OWNER%/%REPO% < "data\raw\_keys\android_keystore_pass.txt" || goto :fail
  )
)
rem ---- PGP key that signs the checksum list of the downloads (once): also a secret, never committed
if exist "data\raw\_keys\release_signing_key.asc" (
  gh secret list --repo %OWNER%/%REPO% 2>nul | findstr /b "RELEASE_GPG_KEY" >nul || (
    echo Storing the release signing key as a GitHub secret...
    gh secret set RELEASE_GPG_KEY --repo %OWNER%/%REPO% < "data\raw\_keys\release_signing_key.asc" || goto :fail
    gh secret set RELEASE_GPG_PASS --repo %OWNER%/%REPO% < "data\raw\_keys\release_signing_pass.txt" || goto :fail
  )
)
rem ---- labels used to review correction reports sent from the map (once)
gh label list --repo %OWNER%/%REPO% --limit 200 2>nul | findstr /b "approved" >nul || (
  gh label create approved --repo %OWNER%/%REPO% --color 2da44e --description "Correction checked; applied at the next rebuild" -f >nul 2>&1
  gh label create rejected --repo %OWNER%/%REPO% --color cf222e --description "Correction not supported by other records" -f >nul 2>&1
  gh label create needs-review --repo %OWNER%/%REPO% --color fbca04 --description "Correction waiting for the owner" -f >nul 2>&1
  gh label create needs-extra-care --repo %OWNER%/%REPO% --color d93f0b --description "New account, many reports, or little evidence" -f >nul 2>&1
  gh label create correction --repo %OWNER%/%REPO% --color 0969da --description "Correction sent from the map" -f >nul 2>&1
)
rem ---- GitHub Pages (set before the push, so the push starts a publish run): published by .github\workflows\pages.yml on every push --------
rem The workflow copies only index.html, guide.html, archive\ and data\ to the site.
gh api repos/%OWNER%/%REPO%/pages >nul 2>&1
if errorlevel 1 (
  echo Turning on GitHub Pages...
  gh api -X POST repos/%OWNER%/%REPO%/pages -f build_type=workflow >nul || goto :fail
) else (
  gh api -X PUT repos/%OWNER%/%REPO%/pages -f build_type=workflow >nul || echo Could not switch Pages to the workflow. Check Settings, Pages, Source = GitHub Actions.
)
for /f "delims=" %%B in ('gh api repos/%OWNER%/%REPO%/pages --jq .build_type') do echo Pages source: %%B ^(should say workflow^)
rem take in commits made on GitHub (bots, other sessions); keep this PC's version where both changed
git fetch origin >nul 2>&1 && git merge -X ours --no-edit origin/main >nul 2>&1
git push -u origin main || goto :fail

echo Waiting for the publish run to start...
timeout /t 15 /nobreak >nul
gh run list --repo %OWNER%/%REPO% --workflow pages.yml --limit 1
set "RUNID="
for /f "delims=" %%R in ('gh run list --repo %OWNER%/%REPO% --workflow pages.yml --limit 1 --json databaseId --jq ".[0].databaseId"') do set "RUNID=%%R"
if not defined RUNID (
  echo No publish run started; starting one now...
  gh workflow run pages.yml --repo %OWNER%/%REPO% >nul 2>&1
  timeout /t 15 /nobreak >nul
  for /f "delims=" %%R in ('gh run list --repo %OWNER%/%REPO% --workflow pages.yml --limit 1 --json databaseId --jq ".[0].databaseId"') do set "RUNID=%%R"
)
if defined RUNID (
  gh run watch %RUNID% --repo %OWNER%/%REPO% --exit-status >nul && (echo Site published.) || (
    echo The publish run failed once. Trying it again...
    gh run view %RUNID% --repo %OWNER%/%REPO% --log-failed 2>nul | findstr /i "error" 
    gh run rerun %RUNID% --repo %OWNER%/%REPO% --failed >nul 2>&1
    timeout /t 10 /nobreak >nul
    gh run watch %RUNID% --repo %OWNER%/%REPO% --exit-status >nul && (echo Site published on the second try.) || (echo The publish run failed again. Copy the error lines above, or open https://github.com/%OWNER%/%REPO%/actions/runs/%RUNID%, and send them to Claude.)
  )
)
echo Starting the offline copies (Android, Windows, Mac, Linux); they take about 15 minutes and appear at
echo   https://myceliation.github.io/vap/spores.html
gh workflow run offline.yml --repo %OWNER%/%REPO% >nul 2>&1 || echo   (could not start it now; it also runs on the 3rd of each month)
echo.
echo Done. The page lives at https://%OWNER%.github.io/%REPO%/
echo The first build takes a minute or two; refresh if it 404s.
start "" "https://%OWNER%.github.io/%REPO%/"
echo.
echo To freeze it later: repo Settings, General, "Archive this repository".
pause
exit /b 0

:fail
echo.
echo Something went wrong above. Nothing on your PC was deleted; fix the
echo message shown and run this script again - it picks up where it stopped.
pause
exit /b 1

:pubdata
rem %1 = data folder, %2 = repository name, %3 = "core" for the main data site (gets the monthly rebuild workflow).
rem Publishes the folder as that repository's only commit.
if not exist "%~1\meta.json" exit /b 0
echo Uploading map data from %~1 to %OWNER%/%~2 ...
if /i "%~3"=="core" (xcopy /e /i /y /q "atlas\datarepo" "%~1" >nul) else (copy /y "atlas\datarepo\.nojekyll" "%~1\" >nul & copy /y "atlas\datarepo\README.md" "%~1\" >nul & copy /y "atlas\datarepo\LICENSE" "%~1\" >nul)
gh repo view %OWNER%/%~2 >nul 2>&1 || gh repo create %OWNER%/%~2 --public --description "Map data for the Decay Atlas, myceliation.github.io/vap" >nul || exit /b 1
set "GIT_INDEX_FILE=%CD%\.git\pubdata.index"
if exist "%CD%\.git\pubdata.index" del /f /q "%CD%\.git\pubdata.index"
git --work-tree="%~1" add -A -f -- . ":!st_half" ":!sites.json" ":!base.json" ":!lines.json" ":!core.json" ":!pts.json"
if errorlevel 1 (set "GIT_INDEX_FILE=" & exit /b 1)
set "DTREE="
for /f %%T in ('git --work-tree^="%~1" write-tree') do set "DTREE=%%T"
set "GIT_INDEX_FILE="
if not defined DTREE exit /b 1
set "DCOMMIT="
for /f %%C in ('git commit-tree %DTREE% -m "Map data"') do set "DCOMMIT=%%C"
if not defined DCOMMIT exit /b 1
git push -f https://github.com/%OWNER%/%~2.git %DCOMMIT%:refs/heads/main || exit /b 1
gh api repos/%OWNER%/%~2/pages >nul 2>&1 || gh api -X POST repos/%OWNER%/%~2/pages -f "source[branch]=main" -f "source[path]=/" >nul
echo   done: https://%OWNER%.github.io/%~2/
exit /b 0
