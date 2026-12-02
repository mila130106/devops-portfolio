package main

import (
"bytes"
"os"
"path/filepath"
"strings"
"testing"
)

func TestClassifyExtension(t *testing.T) {
cases := map[string]string{
"report.pdf":   "documents",
"photo.PNG":    "images",
"clip.mp4":     "videos",
"backup.tar.gz":"archives",
"archive.zip":  "archives",
"notes.custom": "other",
}

for file, want := range cases {
got := classifyExtension(file)
if got != want {
t.Errorf("classifyExtension(%q) = %q, want %q", file, got, want)
}
}
}

func TestDryRunDoesNotMoveFiles(t *testing.T) {
tmp := t.TempDir()
sample := filepath.Join(tmp, "doc.pdf")
if err := os.WriteFile(sample, []byte("hello"), 0o644); err != nil {
t.Fatal(err)
}

var stdout, stderr bytes.Buffer
code := runCLI([]string{"organize", "--dir", tmp, "--dry-run"}, &stdout, &stderr)
if code != 0 {
t.Fatalf("expected exit 0, got %d (stderr: %s)", code, stderr.String())
}

if _, err := os.Stat(sample); err != nil {
t.Fatalf("expected source file to remain in place during dry-run: %v", err)
}
if _, err := os.Stat(filepath.Join(tmp, "documents", "doc.pdf")); !os.IsNotExist(err) {
t.Fatalf("expected target file not to be created during dry-run")
}
if !strings.Contains(stdout.String(), "[DRY-RUN]") {
t.Fatalf("expected [DRY-RUN] in output, got: %s", stdout.String())
}
}

func TestOrganizeMovesFilesIntoCategoryDirs(t *testing.T) {
tmp := t.TempDir()
files := map[string]string{
"spec.pdf":    "documents",
"avatar.jpg":  "images",
"movie.mkv":   "videos",
"bundle.zip":  "archives",
"unknown.bin": "other",
}

for name := range files {
if err := os.WriteFile(filepath.Join(tmp, name), []byte("data"), 0o644); err != nil {
t.Fatal(err)
}
}

var stdout, stderr bytes.Buffer
code := runCLI([]string{"organize", "--dir", tmp}, &stdout, &stderr)
if code != 0 {
t.Fatalf("expected exit 0, got %d (stderr: %s)", code, stderr.String())
}

for name, cat := range files {
if _, err := os.Stat(filepath.Join(tmp, name)); !os.IsNotExist(err) {
t.Errorf("expected original file %s to be moved", name)
}
if _, err := os.Stat(filepath.Join(tmp, cat, name)); err != nil {
t.Errorf("expected %s inside %s: %v", name, cat, err)
}
}
}