#!/bin/sh
# Dashboard: downloads a PNG from the server and paints it if it changed.
#   loop : always awake, downloads every INTERVAL s. Steps aside while KOReader is open.
#   nap  : daily mode. Sleeps until 00:01 and updates. Power button = refresh now;
#          after waking it stays awake GRACE s to open KOReader (steps aside until it closes)
#          or KUAL → Stop dashboard.
#   keys : in both modes, the centre button refreshes (only while the Kindle is awake).
# Usage: run.sh start | nap-start | stop | show
URL="http://192.168.1.130/dashboard.png"  # your server, by IP: the Kindle can't resolve .local names
INTERVAL=60
GRACE=${GRACE:-90}
TZ_LOCAL="CET-1CEST,M3.5.0,M10.5.0/3"  # the Kindle's clock runs in UTC
DIR=$(dirname "$0")
LOG=$DIR/nap.log
PID=/tmp/dashboard.pid
KPID=/tmp/dashboard-keys.pid
KEYDEV=/dev/input/event1  # the Kindle 4's 5-way pad
KEY_OK=194                # centre button
IMG=/tmp/dashboard.png

# URL + battery %, which the server draws in the header
url() {
	echo "$URL?bat=$(lipc-get-prop com.lab126.powerd battLevel)"
}

log() { echo "$(date '+%F %T') $*" >> $LOG; }

# Downloads and paints if it changed ($1 = mode: temp file name; $2 = force to always paint)
# Returns an error only if the download fails.
fetch_paint() {
	new=$IMG.$1  # one per mode: the button and the loop may download at once
	rm -f $new  # BusyBox wget doesn't overwrite
	# this wget has no timeout: if the server doesn't answer it hangs for minutes with wifi on
	wget -q -O $new "$(url $1)" &
	w=$!
	(sleep 20; kill $w 2>/dev/null) &
	wait $w || { rm -f $new; return 1; }
	if cmp -s $new $IMG; then
		rm -f $new
		[ "$2" = force ] || return 0
	else
		mv $new $IMG
	fi
	eips -c && eips -f -g $IMG
}

# After waking, cmState says CONNECTED before the network is up: retry the download
fetch_retry() {
	i=0
	until fetch_paint nap force || [ $i -ge 10 ]; do sleep 3; i=$((i + 1)); done
	log "downloaded after $i retries"
}

secs_to_midnight() {  # until 00:01 local time
	set -- $(TZ=$TZ_LOCAL date '+%H %M %S')
	echo $((86460 - ${1#0} * 3600 - ${2#0} * 60 - ${3#0}))
}

stop_keys() {
	[ -f $KPID ] && kill "$(cat $KPID)" 2>/dev/null
	pkill -f "if=$KEYDEV" 2>/dev/null  # the dd left waiting for a key
	rm -f $KPID
}

case "$1" in
start | nap-start)
	[ -f $PID ] && kill "$(cat $PID)" 2>/dev/null
	stop_keys
	"$0" keys </dev/null >/dev/null 2>&1 &
	echo $! > $KPID
	rm -f $IMG  # on start, always paint even if the image didn't change
	if [ "$1" = start ]; then
		"$0" loop </dev/null >/dev/null 2>&1 &
	else
		"$0" nap </dev/null >/dev/null 2>&1 &
	fi
	echo $! > $PID
	;;
show)
	"$0" paint </dev/null >/dev/null 2>&1 &
	;;
paint)
	trap '' HUP
	sleep 3  # let KUAL finish closing before painting
	fetch_paint show force || { [ -f $IMG ] && eips -f -g $IMG; }  # no network: the last one
	;;
stop)
	[ -f $PID ] && kill "$(cat $PID)" 2>/dev/null
	stop_keys
	rm -f $PID $IMG
	lipc-set-prop com.lab126.powerd preventScreenSaver 0
	;;
keys)
	trap '' HUP
	# each /dev/input event is 16 bytes: time (4 u16), type, code, value (2 u16)
	while true; do
		set -- $(dd if=$KEYDEV bs=16 count=1 2>/dev/null | od -An -tu2)
		[ $# -ge 7 ] || { sleep 5; continue; }  # no device: don't burn CPU
		[ "$5 $6 $7" = "1 $KEY_OK 1" ] || continue  # key (1), centre button, pressed (1)
		pgrep -f reader.lua >/dev/null && continue  # inside KOReader the button is its own
		log "centre button"
		fetch_paint key force
	done
	;;
loop)
	trap '' HUP  # no nohup in this BusyBox: survives closing SSH/KUAL
	lipc-set-prop com.lab126.powerd preventScreenSaver 1
	sleep 3
	while true; do
		if pgrep -f reader.lua >/dev/null; then
			rm -f $IMG  # force a repaint when KOReader closes
		else
			fetch_paint awake
		fi
		sleep $INTERVAL
	done
	;;
nap)
	trap '' HUP
	log "daily mode started"
	sleep 3
	fetch_retry
	while true; do
		lipc-set-prop com.lab126.powerd preventScreenSaver 1
		t=0
		while [ $t -lt $GRACE ]; do  # window to open KOReader or KUAL
			if pgrep -f reader.lua >/dev/null; then
				lipc-set-prop com.lab126.powerd preventScreenSaver 0  # KOReader manages its own sleep
				while pgrep -f reader.lua >/dev/null; do sleep 5; done
				lipc-set-prop com.lab126.powerd preventScreenSaver 1
				sleep 10  # let the system repaint its home screen before covering it
				fetch_retry
				t=0
			fi
			sleep 2
			t=$((t + 2))
		done
		S=${NAP:-$(secs_to_midnight)}  # NAP is for testing only
		log "sleeping $S s"
		echo 0 > /sys/class/rtc/rtc1/wakealarm
		echo $(($(cat /sys/class/rtc/rtc1/since_epoch) + S)) > /sys/class/rtc/rtc1/wakealarm
		echo mem > /sys/power/state  # sleeps here; the alarm or the power button wakes it
		log "awake"
		fetch_retry
	done
	;;
esac
