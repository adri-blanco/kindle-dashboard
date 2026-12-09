#!/bin/sh
# Dashboard: descarga una PNG del servidor y la pinta si cambió.
#   loop : siempre despierto, descarga cada INTERVAL s. Se aparta mientras KOReader está abierto.
#   nap  : modo diario. Duerme hasta las 00:01 y actualiza. Botón de encendido = refrescar ya;
#          tras despertar queda GRACE s despierto para abrir KOReader (se aparta hasta que se cierre)
#          o KUAL → Stop dashboard.
#   keys : en ambos modos, el botón central refresca (solo con el Kindle despierto).
# Uso: run.sh start | nap-start | stop | show
URL="http://192.168.1.130/dashboard.png"  # tu servidor, por IP: el Kindle no resuelve nombres .local
INTERVAL=60
GRACE=${GRACE:-90}
TZ_LOCAL="CET-1CEST,M3.5.0,M10.5.0/3"  # el reloj del Kindle va en UTC
DIR=$(dirname "$0")
LOG=$DIR/nap.log
PID=/tmp/dashboard.pid
KPID=/tmp/dashboard-keys.pid
KEYDEV=/dev/input/event1  # fiveway del Kindle 4
KEY_OK=194                # botón central
IMG=/tmp/dashboard.png

# URL + batería (%, mV, mA) para que el servidor la registre en battery.csv
url() {
	echo "$URL?bat=$(lipc-get-prop com.lab126.powerd battLevel)&mv=$(gasgauge-info -v | tr -dc 0-9)&ma=$(gasgauge-info -l | tr -dc 0-9-)&mode=$1"
}

log() { echo "$(date '+%F %T') $*" >> $LOG; }

# Descarga y pinta si cambió ($1 = modo para el registro de batería; $2 = force para pintar siempre)
# Devuelve error solo si falla la descarga.
fetch_paint() {
	new=$IMG.$1  # uno por modo: el botón y el bucle pueden descargar a la vez
	rm -f $new  # BusyBox wget no sobrescribe
	# este wget no tiene timeout: si el servidor no responde se cuelga minutos con el wifi encendido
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

# Tras despertar, cmState dice CONNECTED antes de que haya red: reintentar la descarga
fetch_retry() {
	i=0
	until fetch_paint nap force || [ $i -ge 10 ]; do sleep 3; i=$((i + 1)); done
	log "descarga tras $i reintentos"
}

secs_to_midnight() {  # hasta las 00:01 hora local
	set -- $(TZ=$TZ_LOCAL date '+%H %M %S')
	echo $((86460 - ${1#0} * 3600 - ${2#0} * 60 - ${3#0}))
}

stop_keys() {
	[ -f $KPID ] && kill "$(cat $KPID)" 2>/dev/null
	pkill -f "if=$KEYDEV" 2>/dev/null  # el dd que queda esperando una tecla
	rm -f $KPID
}

case "$1" in
start | nap-start)
	[ -f $PID ] && kill "$(cat $PID)" 2>/dev/null
	stop_keys
	"$0" keys </dev/null >/dev/null 2>&1 &
	echo $! > $KPID
	rm -f $IMG  # al arrancar, pintar siempre aunque la imagen no haya cambiado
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
	sleep 3  # deja que KUAL termine de cerrarse antes de pintar
	fetch_paint show force || { [ -f $IMG ] && eips -f -g $IMG; }  # sin red: la última
	;;
stop)
	[ -f $PID ] && kill "$(cat $PID)" 2>/dev/null
	stop_keys
	rm -f $PID $IMG
	lipc-set-prop com.lab126.powerd preventScreenSaver 0
	;;
keys)
	trap '' HUP
	# cada evento de /dev/input son 16 bytes: tiempo (4 u16), tipo, código, valor (2 u16)
	while true; do
		set -- $(dd if=$KEYDEV bs=16 count=1 2>/dev/null | od -An -tu2)
		[ $# -ge 7 ] || { sleep 5; continue; }  # sin dispositivo: no quemar CPU
		[ "$5 $6 $7" = "1 $KEY_OK 1" ] || continue  # tecla (1), botón central, pulsada (1)
		pgrep -f reader.lua >/dev/null && continue  # en KOReader el botón es suyo
		log "botón central"
		fetch_paint key force
	done
	;;
loop)
	trap '' HUP  # sin nohup en este BusyBox: sobrevive al cerrar SSH/KUAL
	lipc-set-prop com.lab126.powerd preventScreenSaver 1
	sleep 3
	while true; do
		if pgrep -f reader.lua >/dev/null; then
			rm -f $IMG  # fuerza repintado al cerrar KOReader
		else
			fetch_paint awake
		fi
		sleep $INTERVAL
	done
	;;
nap)
	trap '' HUP
	log "inicio modo diario"
	sleep 3
	fetch_retry
	while true; do
		lipc-set-prop com.lab126.powerd preventScreenSaver 1
		t=0
		while [ $t -lt $GRACE ]; do  # ventana para abrir KOReader o KUAL
			if pgrep -f reader.lua >/dev/null; then
				lipc-set-prop com.lab126.powerd preventScreenSaver 0  # KOReader gestiona su propio reposo
				while pgrep -f reader.lua >/dev/null; do sleep 5; done
				lipc-set-prop com.lab126.powerd preventScreenSaver 1
				sleep 10  # deja que el sistema repinte su pantalla de inicio antes de tapar
				fetch_retry
				t=0
			fi
			sleep 2
			t=$((t + 2))
		done
		S=${NAP:-$(secs_to_midnight)}  # NAP solo para pruebas
		log "duermo $S s"
		echo 0 > /sys/class/rtc/rtc1/wakealarm
		echo $(($(cat /sys/class/rtc/rtc1/since_epoch) + S)) > /sys/class/rtc/rtc1/wakealarm
		echo mem > /sys/power/state  # aquí se duerme; despierta la alarma o el botón de encendido
		log "despierto"
		fetch_retry
	done
	;;
esac
