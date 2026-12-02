package main

import (
"errors"
"flag"
"fmt"
"io"
"os"
"path/filepath"
"sort"
"strings"
)

var categoryByExt = map[string]string{
".pdf":  "documents",
".doc":  "documents",
".docx": "documents",
".txt":  "documents",
".md":   "documents",
".csv":  "documents",
".xls":  "documents",
".xlsx": "documents",
".ppt":  "documents",
".pptx": "documents",

".jpg":  "images",
".jpeg": "images",
".png":  "images",
".gif":  "images",
".webp": "images",
".svg":  "images",

".mp4": "videos",
".mov": "videos",
".avi": "videos",
".mkv": "videos",
".webm": "videos",

".zip": "archives",
".tar": "archives",
".gz":  "archives",
".tgz": "archives",
".rar": "archives",
".7z":  "archives",
}

type MovePlan struct {
Source   string
Target   string
Category string
}

func classifyExtension(filename string) string {
ext := strings.ToLower(filepath.Ext(filename))
if cat, ok := categoryByExt[ext]; ok {
return cat
}
return "other"
}

func uniqueTargetPath(targetDir, filename string) string {
candidate := filepath.Join(targetDir, filename)
if _, err := os.Stat(candidate); errors.Is(err, os.ErrNotExist) {
return candidate
}

ext := filepath.Ext(filename)
base := strings.TrimSuffix(filename, ext)
for i := 1; ; i++ {
nextName := fmt.Sprintf("%s_%d%s", base, i, ext)
candidate = filepath.Join(targetDir, nextName)
if _, err := os.Stat(candidate); errors.Is(err, os.ErrNotExist) {
return candidate
}
}
}

func planOrganization(dir string) ([]MovePlan, error) {
info, err := os.Stat(dir)
if err != nil {
return nil, err
}
if !info.IsDir() {
return nil, fmt.Errorf("path is not a directory: %s", dir)
}

entries, err := os.ReadDir(dir)
if err != nil {
return nil, err
}

var names []string
for _, entry := range entries {
if !entry.IsDir() {
names = append(names, entry.Name())
}
}
sort.Strings(names)

reservedNames := make(map[string]struct{})
var plans []MovePlan

for _, name := range names {
src := filepath.Join(dir, name)
cat := classifyExtension(name)
targetDir := filepath.Join(dir, cat)
dst := uniqueTargetPath(targetDir, name)

for {
if _, exists := reservedNames[dst]; !exists {
break
}
ext := filepath.Ext(name)
base := strings.TrimSuffix(name, ext)
dst = filepath.Join(targetDir, fmt.Sprintf("%s_dup%s", base, ext))
}
reservedNames[dst] = struct{}{}

plans = append(plans, MovePlan{
Source:   src,
Target:   dst,
Category: cat,
})
}

return plans, nil
}

func moveFileCrossDeviceSafe(src, dst string) error {
if err := os.Rename(src, dst); err == nil {
return nil
}

in, err := os.Open(src)
if err != nil {
return err
}
defer in.Close()

out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
if err != nil {
return err
}

if _, err := io.Copy(out, in); err != nil {
out.Close()
_ = os.Remove(dst)
return err
}
if err := out.Close(); err != nil {
return err
}

return os.Remove(src)
}

func executePlans(plans []MovePlan, dryRun bool, out io.Writer) (int, error) {
if len(plans) == 0 {
fmt.Fprintln(out, "No files to organize.")
return 0, nil
}

moved := 0
for _, p := range plans {
if dryRun {
fmt.Fprintf(out, "[DRY-RUN] [%s] %s -> %s\n", p.Category, p.Source, p.Target)
moved++
continue
}

if err := os.MkdirAll(filepath.Dir(p.Target), 0o755); err != nil {
return moved, err
}
if err := moveFileCrossDeviceSafe(p.Source, p.Target); err != nil {
return moved, err
}
fmt.Fprintf(out, "[MOVED] [%s] %s -> %s\n", p.Category, p.Source, p.Target)
moved++
}

return moved, nil
}

func runCLI(args []string, stdout, stderr io.Writer) int {
if len(args) == 0 {
fmt.Fprintln(stderr, "Usage: organizer <organize|preview> [--dir <path>] [--dry-run]")
return 2
}

subcmd := args[0]
var forceDryRun bool
switch subcmd {
case "organize":
forceDryRun = false
case "preview":
forceDryRun = true
case "-h", "--help", "help":
fmt.Fprintln(stdout, "Usage: organizer <organize|preview> [--dir <path>] [--dry-run]")
return 0
default:
fmt.Fprintf(stderr, "Unknown subcommand: %s\n", subcmd)
return 2
}

fs := flag.NewFlagSet(subcmd, flag.ContinueOnError)
fs.SetOutput(stderr)
dirFlag := fs.String("dir", ".", "Target directory to organize")
dryRunFlag := fs.Bool("dry-run", false, "Preview file moves without changing files")

if err := fs.Parse(args[1:]); err != nil {
return 2
}

effectiveDryRun := forceDryRun || *dryRunFlag
plans, err := planOrganization(*dirFlag)
if err != nil {
fmt.Fprintf(stderr, "Error: %v\n", err)
return 1
}

count, err := executePlans(plans, effectiveDryRun, stdout)
if err != nil {
fmt.Fprintf(stderr, "Error after %d items: %v\n", count, err)
return 1
}

if effectiveDryRun {
fmt.Fprintf(stdout, "Dry-run completed: %d file(s) planned.\n", count)
} else {
fmt.Fprintf(stdout, "Organized %d file(s).\n", count)
}
return 0
}

func main() {
os.Exit(runCLI(os.Args[1:], os.Stdout, os.Stderr))
}