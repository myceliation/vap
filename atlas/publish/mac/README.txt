Decay Atlas - offline copy for Mac
==================================

1. Drag "Decay Atlas" into Applications (or anywhere).
2. Open it. The map opens in your web browser at http://localhost:8765/ .
   Nothing is sent anywhere: the app serves the map to this computer only.
3. To stop it, quit Decay Atlas from the Dock.

The first time you open it
--------------------------
The app is not registered with Apple (that costs $99 a year), so macOS blocks it the first time.
- macOS 15 (Sequoia) and later: open it once, choose Done, then go to System Settings,
  Privacy & Security, scroll down, and choose "Open Anyway" next to Decay Atlas.
- Older macOS: Control-click the app, choose Open, then Open again.
After that it opens normally.

Checking the download
---------------------
The release page lists a SHA-256 checksum for every file, a PGP signature, and a GitHub
build record that ties each file to the public source code. In Terminal:
  shasum -a 256 decay-atlas-mac.dmg
and compare it with the list at https://myceliation.github.io/vap/spores.html .

Every place is stored inside the app. Street and satellite layers load only when there is a
connection. Refuge ratings are analysis only, never permission to enter.
Source code: https://github.com/myceliation/vap
