#!/bin/sh
# Compares the whole port with Python aiogram on new random inputs, and stops at nothing: every failure is listed at the end.
#
#   PYTHON=venv/bin/python EXAMPLES=../aiogram-python/examples MONGOD=/path/to/mongod tools/verify.sh [SEED] [SIZE]
#
# PYTHON has "aiogram[redis,mongo,i18n,proxy]==3.34.0" and pyyaml; EXAMPLES is the `examples` directory of the aiogram
# repository at v3.34.0. Needs redis-server. SIZE multiplies the number of cases (1 takes about 20 minutes on two cores).
# MONGOD=FILE is a real MongoDB server; without it that part is left out.
# PYLIB=DIR with `cryptography` also compares signatures of Web Apps. NOBUILD=1 takes the programs in target/ as they are.
# BREAK=1 spoils the port's answers: then every tool that knows this switch must fail.
cd "$(dirname "$0")/.." || exit 2
SEED=${1:-$(date +%s)}; SIZE=${2:-1}; PYTHON=${PYTHON:-python3}; FAILED=; LOGS=target/verify; mkdir -p "$LOGS"
build() { [ -n "$NOBUILD" ] || blood build --dev "$1.main" -o "target/$2" > "$LOGS/build_$2.txt" 2>&1 || { echo "BUILD FAILED $2, see $LOGS/build_$2.txt"; FAILED="$FAILED build:$2"; }; }
check() {
    name=$1; shift
    if "$@" > "$LOGS/$name.txt" 2>&1; then echo "ok      $name: $(grep -v '^ *$' "$LOGS/$name.txt" | tail -1 | cut -c1-200)"
    else echo "FAILED  $name, see $LOGS/$name.txt: $(tail -1 "$LOGS/$name.txt" | cut -c1-200)"; FAILED="$FAILED $name"; fi
}
py() { name=$1; shift; check "$name" "$PYTHON" "tools/$@"; }
echo "seed $SEED, size $SIZE"
build diffhost diffhost
py api diff_api.py $((15 * SIZE)) "$SEED"
N=$((6 * SIZE)) py invalid diff_invalid.py "$SEED"
N=$((10 * SIZE)) py shortcuts diff_shortcuts.py "$SEED"
build diffhost.wire wire;          py wire diff_wire.py --proxy
build diff_text diff_text;         py text diff_text.py $((500 * SIZE)) "$SEED"
build diff_filters diff_filters;   py filters diff_filters.py $((1000 * SIZE)) "$SEED"
build diff_dispatch diff_dispatch; py dispatch diff_dispatch.py $((2000 * SIZE)) "$SEED"
build diff_dispatch.live live;     py live check_live.py
build diff_fsm diff_fsm;           py fsm diff_fsm.py $((300 * SIZE)) "$SEED"
py scene diff_scene.py $((500 * SIZE)) "$SEED"
if [ -n "$MONGOD" ]; then export MONGOD; py mongo diff_mongo.py $((100 * SIZE)) "$SEED"; fi
build diff_world diff_world
for part in tables named floods rules world rich synth passed modes markup commands; do py "world_$part" diff_world.py $part $((500 * SIZE)) "$SEED"; done
build diff_modeling diff_modeling;        py modeling diff_modeling.py $((100 * SIZE)) "$SEED"
build diff_modeling.actors diff_actors;   py actors diff_actors.py $((60 * SIZE)) "$SEED"
if [ -n "$EXAMPLES" ]; then
    for n in echo form error_handling context_addition_from_filter own_filter specify_updates stars_invoice multi_file_bot multibot scene quiz_scene \
        echo_bot_webhook echo_bot_webhook_ssl web_app without_dispatcher; do
        build "bots.$n" "bot_$n"; py "example_$n" e2e_bots.py "$EXAMPLES" "$n"
    done
fi
if [ -n "$FAILED" ]; then echo "FAILED:$FAILED"; exit 1; fi
echo "all equal"
