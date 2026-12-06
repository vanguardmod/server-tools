module github.com/vanguardmod/server-tools/stats-shipper

// Standard library only: the shipper ships as one static binary inside the
// Pterodactyl image and next to systemd servers, so it must not pull in
// anything that needs cgo or a runtime.
go 1.24
