//go:build unix

package tail

import (
	"fmt"
	"os"
	"syscall"
)

// fileID is "<device>:<inode>": stable for one file across shipper
// restarts and different after a rename-style log rotation, which is how
// the tailer tells "same games.log, continue at the saved offset" from
// "rotated while we were down, start the new file at 0".
func fileID(fi os.FileInfo) string {
	if st, ok := fi.Sys().(*syscall.Stat_t); ok {
		return fmt.Sprintf("%d:%d", uint64(st.Dev), uint64(st.Ino))
	}
	return ""
}
