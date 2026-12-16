#!/bin/sh
# Convert a duration in milliseconds to a sample count at 16 kHz.
case "${1:-}" in
    ''|*[!0-9]*) echo "Expected milliseconds" >&2; exit 2 ;;
esac
echo "$(( $1 * 16 ))"
