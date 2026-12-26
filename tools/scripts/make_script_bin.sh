#!/usr/bin/env bash

set -euo pipefail

help() {
    echo "Syntax: ./make_script_bin.sh [OPTIONS] FILE..."
    echo "options:"
    echo "  -h | --help         print this help message and exit"
    echo "  -i | --include      append an include directory for the assembler"
    echo "  -a | --assembler    path to the assembler executable"
    echo "  -E | --enumproc     path to the enumproc executable for translating enums to preproc #defines"
    echo "  -o | --objcopy      path to the objcopy executable for data extraction"
    echo "  -d | --out-dir      directory for output files (default: current directory)"
    echo "  -M | --depfile      output a compiler-generated depfile for the source"
    echo "  -P | --parent-dir   use the parent directory name of each input script to avoid name collisions"
    echo "  --define NAME       define a preprocessor symbol for every script"
    echo "  --fatal-warnings    fail on any assembler warning, such as a value cut to fit its operand"
}

INCLUDE_ARGS=()
SCRIPT_FILES=()
AS="arm-none-eabi-gcc"
OBJCOPY="arm-none-eabi-objcopy"
LD="arm-none-eabi-ld"
OUTDIR="."
MD=""
USE_PARENT_DIR=0
AS_FLAGS=()

while [[ $# -gt 0 ]] ; do
    case $1 in 
        -h|--help)
            help
            exit 0
            ;;
        -i|--include)
            INCLUDE_ARGS+=("-I$2")
            shift
            shift
            ;;
        -a|--assembler)
            AS="$2"
            shift
            shift
            ;;
        -E|--enumproc)
            ENUMPROC="$2"
            shift
            shift
            ;;
        -o|--objcopy)
            OBJCOPY="$2"
            shift
            shift
            ;;
        -d|--out-dir)
            OUTDIR="$2"
            shift
            shift
            ;;
        -M|--depfile)
            MD="-MD -MF $2"
            shift
            shift
            ;;
        -P|--parent-dir)
            USE_PARENT_DIR=1
            shift
            ;;
        --fatal-warnings)
            # Platinum Oxide: the test kit build passes this, so a message or
            # label id cut to fit a one-byte operand stops the build.
            AS_FLAGS+=("-Wa,--fatal-warnings")
            shift
            ;;
        --define)
            INCLUDE_ARGS+=("-D$2")
            shift
            shift
            ;;
        *)
            SCRIPT_FILES+=("$1")
            shift
            ;;
    esac
done

if [[ -z ${ENUMPROC:-} ]]; then echo "error: enumproc not specified!"; exit 1; fi

# Platinum Oxide: the game reads a movement two bytes at a time, so one that
# starts at an odd address never ends and the scene freezes. A text or a byte
# placed before it does that, and `.balign 4, 0` in front of the label mends it.
# Three scenes froze so for up to 90 days (Ian, 2026-12-26: stop the build).
check_movements() {
    local source="$1" object="$2" labels odd
    labels=$(grep -oE '^[^@]*Apply[A-Za-z]*Movement[[:space:]][^@]*' "$source" | grep -oE '[A-Za-z_][A-Za-z0-9_]*[[:space:]]*$' | sort -u) || return 0
    odd=$("$NM" "$object" | awk -v want="$labels" '
        BEGIN { n = split(want, w, /[[:space:]]+/); for (i = 1; i <= n; i++) if (w[i] != "") use[w[i]] = 1 }
        ($3 in use) && $1 ~ /[13579bdfBDF]$/ { printf " %s", $3 }')
    if [[ -n "$odd" ]]; then
        echo "error: $source: movement at an odd address, which freezes the scene:$odd. Put '.balign 4, 0' before it." >&2
        return 1
    fi
}
NM="${OBJCOPY%objcopy*}nm"

for script_file in "${SCRIPT_FILES[@]}" ; do
    script_fname=${script_file##*/}
    script_noext=${script_fname%.*}

    if [[ $USE_PARENT_DIR -eq 1 ]]; then
        parent_dir_name=$(basename "$(dirname "$script_file")")
        script_noext="${parent_dir_name}/${script_noext}"
    fi

    # Target output files
    script_obj="$OUTDIR/$script_noext.o"
    script_bin="$OUTDIR/$script_noext"

    # Convert + clean-up
    $AS $MD -E -x assembler-with-cpp "${INCLUDE_ARGS[@]}" "$script_file" \
        | $ENUMPROC \
        | $AS -x assembler-with-cpp ${AS_FLAGS[@]+"${AS_FLAGS[@]}"} -o "$script_obj" -c -
    if ! check_movements "$script_file" "$script_obj"; then rm -f "$script_obj" "$script_bin"; exit 1; fi
    $OBJCOPY -O binary --file-alignment 4 "$script_obj" "$script_bin"
    $LD "$script_obj" -o "$script_obj.dummy"
    rm "$script_obj" "$script_obj.dummy"
done
