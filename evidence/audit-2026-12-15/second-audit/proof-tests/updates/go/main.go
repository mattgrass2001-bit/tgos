// Shows how Go's encoding/json (the decoder that containers/image's policy parser is built on: Decoder.Token for every
// object key, Decoder.Decode for values) reads a policy.json with a byte that is not UTF-8 inside a scope name.
// Not containers/image itself: that part of U-2 stays THEORETICAL until skopeo is run with the file.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
)

func main() {
	data := []byte(`{"default":[{"type":"reject"}],"transports":{"docker":{"ghcr.io/NS":[{"type":"insecureAcceptAnything"}],"registry.example.org/caf` + "\xe9" + `":[{"type":"reject"}]}}}`)
	fmt.Println("json.Valid:", json.Valid(data))
	var m struct {
		Default    []map[string]string
		Transports map[string]map[string][]map[string]string
	}
	err := json.Unmarshal(data, &m)
	fmt.Println("json.Unmarshal error:", err)
	for k, v := range m.Transports["docker"] {
		fmt.Printf("scope %q -> %v\n", k, v)
	}
	dec := json.NewDecoder(bytes.NewReader(data))
	n := 0
	for {
		t, err := dec.Token()
		if err != nil {
			fmt.Println("Decoder.Token ended with:", err, "after", n, "tokens")
			break
		}
		n++
		if s, ok := t.(string); ok && bytes.Contains([]byte(s), []byte("caf")) {
			fmt.Printf("Decoder.Token key: %q\n", s)
		}
	}
	os.Exit(0)
}
