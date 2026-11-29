Decay Atlas - offline copy for Linux
====================================

1. Unpack:  tar -xzf decay-atlas-linux.tar.gz
2. Start:   "Decay Atlas/decay-atlas.sh"
   The map opens in your web browser at http://localhost:8765/ . It is served to this
   computer only. Close the terminal or press Ctrl+C to stop.
3. Optional: "Decay Atlas/decay-atlas.sh --shortcut" adds it to your applications menu.

Works on 64-bit Intel/AMD and ARM (Raspberry Pi 4 and later). If the bundled server will
not run, the script falls back to Python 3.

Checking the download:  sha256sum -c SHA256SUMS --ignore-missing
PGP:  gpg --import release-key.asc && gpg --verify SHA256SUMS.asc SHA256SUMS
Details: https://myceliation.github.io/vap/spores.html   Source: https://github.com/myceliation/vap

Your own notes on places are kept by the browser for http://localhost:8765 and are not
touched when you replace this folder with a newer copy. Use "Export my notes" on the map to
keep a file copy as well.

Refuge ratings are analysis only, never permission to enter.
