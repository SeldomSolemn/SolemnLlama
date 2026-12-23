#!/usr/bin/env bash
# mk.sh <tree>   build vbench and kcmp against <tree>/build
t=$(readlink -f "$1")
d=$(dirname "$(readlink -f "$0")")
g++ -O2 -std=c++17 -I"$t/include" -I"$t/ggml/include" "$d/kcmp.cpp" -o "$t/build/bin/kcmp" -L"$t/build/bin" -lggml -lggml-base -Wl,-rpath,"$t/build/bin"
g++ -O2 -std=c++17 -Wno-deprecated-declarations -I"$t/include" -I"$t/ggml/include" "$d/vbench.cpp" -o "$t/build/bin/vbench" -L"$t/build/bin" -lllama -lggml -lggml-base -Wl,-rpath,"$t/build/bin"
