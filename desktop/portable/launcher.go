// Colibri Portable launcher. Standard library only.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

func main() {
	self, err := os.Executable()
	if err != nil {
		fail(err)
		return
	}
	root := filepath.Dir(self)
	if runtime.GOOS == "darwin" {
		root = filepath.Clean(filepath.Join(root, "..", "Resources"))
	}
	py := filepath.Join(root, "runtime", "python-runtime", "bin", "python3")
	if runtime.GOOS == "windows" {
		py = filepath.Join(root, "runtime", "python-runtime", "pythonw.exe")
	}
	cmd := exec.Command(py, append([]string{"-I", filepath.Join(root, "manager.py")}, os.Args[1:]...)...)
	cmd.Dir = root
	cmd.Env = append(os.Environ(), "PYTHONUTF8=1", "PYTHONNOUSERSITE=1")
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	if runtime.GOOS == "windows" {
		// GUI-subsystem apps need valid redirected handles even without a console.
		logDir := os.Getenv("LOCALAPPDATA")
		if logDir != "" {
			logDir = filepath.Join(logDir, "ColibriPortable")
			if err := os.MkdirAll(logDir, 0700); err == nil {
				log, err := os.OpenFile(filepath.Join(logDir, "native-launcher.log"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
				if err == nil {
					defer log.Close()
					cmd.Stdout, cmd.Stderr = log, log
				}
			}
		}
	}
	if err := cmd.Run(); err != nil {
		fail(err)
	}
}

func fail(err error) {
	fmt.Fprintln(os.Stderr, "Colibri:", err)
	home, e := os.UserHomeDir()
	if e == nil {
		_ = os.WriteFile(filepath.Join(home, "colibri-launch-error.txt"), []byte(err.Error()+"\n"), 0600)
	}
	os.Exit(1)
}
