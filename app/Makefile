B ?= build
K = ../kolibrios
CFLAGS = -m32 -Os -march=i686 -ffreestanding -fno-pic -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables -mno-sse -Wall -Wextra -I$K/app

all: $(B)/PROBE $(B)/CLOCK
$(B)/PROBE: $(B)/probe.elf
	objcopy -O binary $< $@
$(B)/CLOCK: $(B)/clock.elf
	objcopy -O binary $< $@
$(B)/probe.elf: probe.c $K/driver/net80211/crypto.c $K/driver/wifi_api.h $(addprefix $K/app/,start.S app.lds kos.h store.h cards.h)
	@mkdir -p $(B)
	gcc $(CFLAGS) -ffunction-sections -Wl,--gc-sections -nostdlib -static -Wl,--build-id=none,-T,$K/app/app.lds,-z,noexecstack $K/app/start.S probe.c $K/driver/net80211/crypto.c -o $@
$(B)/clock.elf: clock.c zone.h $(addprefix $K/app/,start.S app.lds kos.h)
	@mkdir -p $(B)
	gcc $(CFLAGS) -ffunction-sections -Wl,--gc-sections -nostdlib -static -Wl,--build-id=none,-T,$K/app/app.lds,-z,noexecstack $K/app/start.S clock.c -o $@
.PHONY: all
.DELETE_ON_ERROR:
