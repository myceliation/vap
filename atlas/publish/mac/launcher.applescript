-- Decay Atlas for Mac: starts the small local server inside this app and opens the map in the web browser.
-- The app stays in the Dock while the map is being served; quit it from the Dock to stop the server.
property srvPid : ""
property srvLog : "/tmp/decay-atlas.log"

on run
	set appPath to POSIX path of (path to me)
	set srv to appPath & "Contents/Resources/atlas-serve"
	set site to appPath & "Contents/Resources/www"
	set srvPid to do shell script quoted form of srv & " " & quoted form of site & " > " & srvLog & " 2>&1 & echo $!"
end run

on reopen
	try
		do shell script "u=$(grep -o 'http://localhost:[0-9]*/' " & srvLog & " | head -1); [ -n \"$u\" ] && open \"$u\""
	end try
end reopen

on quit
	if srvPid is not "" then
		try
			do shell script "kill " & srvPid & " 2>/dev/null || true"
		end try
	end if
	continue quit
end quit
