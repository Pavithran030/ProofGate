// Guest-only helper. Derive test ownership from declarations before interpreting events.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

func main() {
	index := make(map[string]map[string]string)
	err := filepath.WalkDir(".", func(path string, entry fs.DirEntry, err error) error {
		if err != nil { return err }
		if entry.IsDir() && path != "." && (entry.Name() == "vendor" || entry.Name() == "testdata" || strings.HasPrefix(entry.Name(), ".") || strings.HasPrefix(entry.Name(), "_")) {
			return filepath.SkipDir
		}
		if !strings.HasSuffix(path, "_test.go") { return nil }
		file, err := parser.ParseFile(token.NewFileSet(), path, nil, parser.SkipObjectResolution)
		if err != nil { return err }
		dir := filepath.Dir(path)
		if index[dir] == nil { index[dir] = make(map[string]string) }
		for _, decl := range file.Decls {
			fn, ok := decl.(*ast.FuncDecl)
			if !ok || fn.Recv != nil { continue }
			name := fn.Name.Name
			if !(strings.HasPrefix(name, "Test") || strings.HasPrefix(name, "Fuzz") || strings.HasPrefix(name, "Example")) { continue }
			if name == "TestMain" || index[dir][name] != "" { return fmt.Errorf("unsupported or ambiguous test entry") }
			index[dir][name] = path
		}
		return nil
	})
	if err != nil || json.NewEncoder(os.Stdout).Encode(index) != nil { os.Exit(2) }
}
