B ?= build
CFLAGS = -m32 -Os -march=i686 -ffreestanding -fno-pic -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables -mno-sse -Wall -Wextra

all: $(B)/WIFI $(B)/NETTEST $(B)/LAGTEST $(B)/PROBE
$(B)/PROBE: $(B)/probe.elf
	objcopy -O binary $< $@
$(B)/probe.elf: probe.c ../driver/net80211/crypto.c start.S app.lds kos.h store.h cards.h ../driver/wifi_api.h
	@mkdir -p $(B)
	gcc $(CFLAGS) -ffunction-sections -Wl,--gc-sections -nostdlib -static -Wl,--build-id=none,-T,app.lds,-z,noexecstack start.S probe.c ../driver/net80211/crypto.c -o $@
$(B)/LAGTEST: $(B)/lagtest.elf
	objcopy -O binary $< $@
$(B)/WIFI: $(B)/wifi.elf
	objcopy -O binary $< $@
$(B)/NETTEST: $(B)/nettest.elf
	objcopy -O binary $< $@
$(B)/%.elf: %.c start.S app.lds kos.h store.h cards.h ../driver/wifi_api.h
	@mkdir -p $(B)
	gcc $(CFLAGS) -nostdlib -static -Wl,--build-id=none,-T,app.lds,-z,noexecstack start.S $< -o $@
.DELETE_ON_ERROR:
