//go:build !unix

package tail

import "os"

// fileID: no inode outside unix (the shipper targets Linux servers; this
// only keeps `go build` working elsewhere for development). Rotation is
// then detected by size only.
func fileID(fi os.FileInfo) string { return "" }
