#!/bin/sh
actual=$(/bin/sh /opt/product/samples.sh 250) || {
    echo "The application failed to process 250 ms" >&2
    exit 1
}
echo "For 250 ms at 16 kHz: expected 4000 samples, received $actual"
[ "$actual" = "4000" ]
