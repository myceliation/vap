// atlas-serve: shows the offline copy of the Decay Atlas in the computer's web browser.
// The map has to be served over http:// (browsers block most of it when opened straight from a file), so this
// program serves one folder on http://localhost (this computer only; nothing is reachable from other machines)
// and opens the browser at it. It reads only the folder it is given and writes nothing.
//
// Usage: atlas-serve [folder]
// With no folder it looks for "www" beside the program, then ../Resources/www (the Mac app layout).
// It stops when its window is closed, when the Mac app is quit, or after -idle minutes with no requests (0 = never).
package main

import (
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync/atomic"
	"time"
)

func findSite(arg string) string {
	if arg != "" {
		return arg
	}
	exe, err := os.Executable()
	if err == nil {
		exe, _ = filepath.EvalSymlinks(exe)
		dir := filepath.Dir(exe)
		for _, c := range []string{"www", "../www", "../Resources/www"} {
			p := filepath.Join(dir, c)
			if st, err := os.Stat(filepath.Join(p, "index.html")); err == nil && !st.IsDir() {
				return p
			}
		}
	}
	return "www"
}

func openBrowser(url string) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("open", url)
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	if err := cmd.Start(); err != nil {
		fmt.Println("Open this address in your web browser:", url)
	}
}

func main() {
	noOpen := flag.Bool("no-browser", false, "do not open the browser")
	idle := flag.Int("idle", 0, "stop after this many minutes with no requests (0 = run until closed)")
	flag.Parse()
	site, _ := filepath.Abs(findSite(flag.Arg(0)))
	if _, err := os.Stat(filepath.Join(site, "index.html")); err != nil {
		fmt.Println("Could not find the map files (index.html) in", site)
		os.Exit(1)
	}
	var ln net.Listener
	var err error
	port := 0
	for p := 8765; p <= 8790; p++ {
		if ln, err = net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", p)); err == nil {
			port = p
			break
		}
	}
	if ln == nil {
		fmt.Println("No free port between 8765 and 8790:", err)
		os.Exit(1)
	}
	var last atomic.Int64
	last.Store(time.Now().Unix())
	files := http.FileServer(http.Dir(site))
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		last.Store(time.Now().Unix())
		if strings.HasSuffix(r.URL.Path, ".webmanifest") {
			w.Header().Set("Content-Type", "application/manifest+json")
		}
		w.Header().Set("Cache-Control", "no-cache")
		files.ServeHTTP(w, r)
	})
	if *idle > 0 {
		go func() {
			for range time.Tick(time.Minute) {
				if time.Now().Unix()-last.Load() > int64(*idle)*60 {
					os.Exit(0)
				}
			}
		}()
	}
	url := fmt.Sprintf("http://localhost:%d/", port)
	fmt.Println("Decay Atlas offline copy:", url)
	fmt.Println("Serving", site, "to this computer only. Close this window to stop.")
	if !*noOpen {
		openBrowser(url)
	}
	if err := http.Serve(ln, h); err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
}
