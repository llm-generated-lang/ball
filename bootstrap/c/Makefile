CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -pedantic -pthread
LDLIBS ?= -lm -ldl

.PHONY: all check clean native-runtime

all: bounce

bounce: bounce.c banned.h
	$(CC) $(CFLAGS) -o $@ bounce.c $(LDLIBS)

native-runtime: bounce.c banned.h
	$(CC) $(CFLAGS) -march=native -static -DRILL_NATIVE_RUNTIME -o ../../subprojects/compiler/native_runtime.core bounce.c $(LDLIBS)
	cat ../../subprojects/compiler/native_runtime.core > ../../subprojects/compiler/native_runtime
	printf '\nRILL_NATIVE_CSRC_V1\n' >> ../../subprojects/compiler/native_runtime
	cat bounce.c >> ../../subprojects/compiler/native_runtime
	printf '\nRILL_NATIVE_BANNED_V1\n' >> ../../subprojects/compiler/native_runtime
	cat banned.h >> ../../subprojects/compiler/native_runtime
	chmod 755 ../../subprojects/compiler/native_runtime
	rm -f ../../subprojects/compiler/native_runtime.core

check: bounce
	./check.sh

clean:
	rm -f bounce
