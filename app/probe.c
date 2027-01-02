#include "store.h"
#include "cards.h"
#include "../kolibrios/driver/net80211/crypto.h"

#define PORT 7012
#define CHUNK 65536
#define LOG_MAX 8192

struct file_answer { int error, done; };

static uint8_t in[CHUNK + 1024], out[CHUNK + 1024], session[20];
static char key[65];
static uint32_t in_seq;
static volatile int watch_limit, last_contact;

void *memcpy(void *d, const void *s, size_t n)
{
	void *r = d;
	__asm__ volatile("rep movsb" : "+D"(d), "+S"(s), "+c"(n) : : "memory");
	return r;
}

void *memset(void *d, int c, size_t n)
{
	void *r = d;
	__asm__ volatile("rep stosb" : "+D"(d), "+c"(n) : "a"(c) : "memory");
	return r;
}

size_t strlen(const char *s)
{
	return len(s);
}

static uint64_t rdtsc(void)
{
	uint32_t lo, hi;

	__asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
	return (uint64_t)hi << 32 | lo;
}

static int uptime(void)
{
	return sys(26, 9, 0, 0, 0, 0);
}

/** Make a network call that also returns an error code. */
static int net(int fn, int s, const void *p, int n, int flags, int *err)
{
	int a = 75, b = fn;

	__asm__ volatile("int $0x40" : "+a"(a), "+b"(b) : "c"(s), "d"(p), "S"(n), "D"(flags) : "memory", "cc");
	*err = b;
	return a;
}

/**
 * Take a waiting connection. Returns its socket, or -1 if there is none. In that case the kernel
 * of 2026-12-22 writes its answer in edx and ebp instead of eax and ebx.
 */
static int accept(int s)
{
	int a = 75, b = 5, d = 0;

	__asm__ volatile("push %%ebp; int $0x40; pop %%ebp" : "+a"(a), "+b"(b), "+d"(d) : "c"(s), "S"(0), "D"(0) : "memory", "cc");
	return d == -1 ? -1 : a;
}

static int patience;

/** Read exactly n bytes. Returns 0, or -1 if the other side is gone or silent for too long. */
static int receive(int s, void *buf, int n)
{
	uint8_t *p = buf;
	int r, err, last = uptime();

	while (n) {
		r = net(7, s, p, n, 0x40, &err);
		if (r > 0) {
			p += r;
			n -= r;
			last = uptime();
		} else if (r != -1 || err != 6 || uptime() - last > patience) {
			return -1;
		} else {
			sys(23, 1, 0, 0, 0, 0);
		}
	}
	return 0;
}

/** Send n bytes. Returns 0, or -1 if the other side takes nothing for 30 seconds. */
static int transmit(int s, const void *buf, int n)
{
	const uint8_t *p = buf;
	int r, err, last = uptime();

	while (n) {
		r = net(6, s, p, n > 1400 ? 1400 : n, 0, &err);
		if (r > 0) {
			p += r;
			n -= r;
			last = uptime();
		} else if (r < -1 || (r == -1 && err != 6 && err != 1) || uptime() - last > 3000) {
			return -1;
		} else {
			sys(5, 1, 0, 0, 0, 0);
		}
	}
	return 0;
}

/** Do a file operation that reports the number of bytes. */
static struct file_answer file_at(int fn, const char *name, uint32_t pos, void *data, int size)
{
	struct file_request f = { fn, pos, 0, size, data, 0, name };
	int a = 70, b = (int)&f;

	__asm__ volatile("int $0x40" : "+a"(a), "+b"(b) : "c"(0), "d"(0), "S"(0), "D"(0) : "memory", "cc");
	return (struct file_answer){ a, b };
}

static uint32_t u32(const uint8_t *p)
{
	uint32_t v;

	memcpy(&v, p, 4);
	return v;
}

/** Keep the processor busy for some time and measure how long other work makes this program wait. */
static int measure(uint32_t ms, uint8_t *o)
{
	uint64_t t = rdtsc(), n, start;
	uint32_t per_ms, longest = 0, lost = 0, r[6] = { 0 }, d;

	sys(5, 20, 0, 0, 0, 0);
	per_ms = (uint32_t)(rdtsc() - t) / 200;
	start = t = rdtsc();
	while (t - start < (uint64_t)per_ms * ms) {
		n = rdtsc();
		d = n - t;
		t = n;
		if (d > longest)
			longest = d;
		if (d < per_ms / 10)
			continue;
		lost += d / (per_ms / 10);
		r[d < 5 * per_ms ? 2 : d < 20 * per_ms ? 3 : d < 100 * per_ms ? 4 : 5]++;
	}
	r[0] = longest / (per_ms / 1000 + 1);
	r[1] = lost / 10;
	memcpy(o, r, sizeof(r));
	return sizeof(r);
}

/** Reset the machine at once through the Intel chipset, without closing anything. */
static void hard_reset(void)
{
	if (sys(46, 0, 0xcf9, 0xcf9, 0, 0))
		return;
	__asm__ volatile("outb %b0, %w1" : : "a"(2), "d"(0xcf9));
	sys(5, 1, 0, 0, 0, 0);
	__asm__ volatile("outb %b0, %w1" : : "a"(6), "d"(0xcf9));
}

/**
 * Restart the machine when nobody has sent a request for watch_limit hundredths of a second. This thread
 * must not use the network: when the network code of the kernel is stuck, each network call waits for ever.
 */
__attribute__((noreturn)) static void watch(void)
{
	for (;;) {
		sys(5, 100, 0, 0, 0, 0);
		if (!watch_limit || uptime() - last_contact < watch_limit)
			continue;
		watch_limit = 0;
		hard_reset();
		sys(5, 300, 0, 0, 0, 0);
		sys(18, 9, 3, 0, 0, 0);
	}
}

/** Carry out one request. Returns the size of the answer in o. */
static int command(uint8_t *c, int n, uint8_t *o)
{
	char *name = (char *)c + 9;
	uint32_t a, b;
	struct file_answer f;
	int i, size = 0, last;

	if (n < 9)
		return 0;
	c[n] = 0;
	a = u32(c + 1);
	b = u32(c + 5);
	switch (c[0]) {
	case 'I': {
		static struct card cards[MAX_CARDS];
		static int n;
		int h;

		if (!n)
			n = find_cards(cards);
		h = n ? cards[0].handle : 0;
		memset(o, 0, 12 + sizeof(struct wifi_status) + LOG_MAX);
		((int *)o)[0] = uptime();
		((int *)o)[1] = sys(14, 0, 0, 0, 0, 0);
		((int *)o)[2] = sizeof(struct wifi_status);
		if (h && h != -1) {
			ioctl(h, WIFI_STATUS, 0, 0, o + 12, sizeof(struct wifi_status));
			ioctl(h, WIFI_LOG, 0, 0, o + 12 + sizeof(struct wifi_status), LOG_MAX);
		}
		return 12 + sizeof(struct wifi_status) + LOG_MAX;
	}
	case 'P':
		last = 1;
		for (i = 1; i <= last && i < 60; i++) {
			memset(in, 0, 1024);
			last = sys(9, (int)in, i, 0, 0, 0);
			if (*(uint16_t *)(in + 50) == 9)
				continue;
			memcpy(o + size, in, 80);
			size += 80;
		}
		return size;
	case 'S':
		if ((b >> 16) * (b & 0xffff) * 3 > CHUNK)
			return 0;
		sys(36, (int)o, b, a, 0, 0);
		return (b >> 16) * (b & 0xffff) * 3;
	case 'K':
		*(int *)o = sys(72, 1, a, b, 0, 0);
		return 4;
	case 'M':
		sys(18, 19, 4, a, 0, 0);
		sys(18, 19, 5, b, 0, 0);
		return 1;
	case 'G':
		return measure(a > 20000 ? 20000 : a, o);
	case 'D':
		while (size < 4096) {
			int ch = 63, more = 2;

			__asm__ volatile("int $0x40" : "+a"(ch), "+b"(more) : : "memory", "cc");
			if (more != 1)
				break;
			o[size++] = ch;
		}
		return size;
	case 'X':
		*(int *)o = sys(18, 18, a, 0, 0, 0);
		return 4;
	case 'B':
		if (a == 100)
			hard_reset();
		else
			sys(18, 9, a, 0, 0, 0);
		return 1;
	case 'A':
		watch_limit = a ? (a < 60 ? 60 : a > 3600 ? 3600 : a) * 100 : 0;
		*(int *)o = watch_limit / 100;
		return 4;
	case 'L': case 'F':
		if (b > (c[0] == 'L' ? 200 : CHUNK))
			return 0;
		memset(o, 0, 8);
		f = file_at(c[0] == 'L', name, a, o + 8, b);
		memcpy(o, &f, 8);
		return f.error && f.error != 6 ? 8 : 8 + (c[0] == 'L' ? 32 + (int)b * 304 : f.done > 0 ? f.done : 0);
	case 'W': case 'N': case 'R': {
		int text = len(name) + 1;

		if (9 + text > n)
			return 0;
		if (c[0] == 'W')
			f = file_at(a ? 3 : 2, name, a, name + text, n - 9 - text);
		else if (c[0] == 'N')
			f = file_at(10, name, 0, name + text, 0);
		else {
			struct file_request q = { 7, 0, (uint32_t)(name + text), 0, 0, 0, name };

			f = (struct file_answer){ sys(70, (int)&q, 0, 0, 0, 0), 0 };
		}
		memcpy(o, &f, 8);
		return 8;
	}
	case 'T':
		f = file_at(8, name, 0, 0, 0);
		memcpy(o, &f, 8);
		return 8;
	}
	return 0;
}

/**
 * Prove to each other that both sides know the key. Returns 0 if they do. The other side must
 * speak first, because KolibriOS accepts a connection before data can be sent on it.
 */
static int greet(int s)
{
	static uint32_t counter;
	uint8_t msg[33], mac[20], hello[24], answer[20];
	uint64_t seed[2] = { rdtsc(), ++counter };

	patience = 500;
	if (receive(s, hello, 24) || ct_differs(hello, (const uint8_t *)"KPROBE1\n", 8))
		return -1;
	hmac_sha1((uint8_t *)key, len(key), (uint8_t *)seed, sizeof(seed), mac);
	memcpy(msg + 1, mac, 16);
	memcpy(msg + 17, hello + 8, 16);
	memcpy(hello + 8, mac, 16);
	if (transmit(s, hello, 24) || receive(s, answer, 20))
		return -1;
	msg[0] = 'C';
	hmac_sha1((uint8_t *)key, len(key), msg, 33, mac);
	if (ct_differs(mac, answer, 20))
		return -1;
	msg[0] = 'S';
	hmac_sha1((uint8_t *)key, len(key), msg, 33, mac);
	msg[0] = 'K';
	hmac_sha1((uint8_t *)key, len(key), msg, 33, session);
	in_seq = 0;
	patience = 3000;
	return transmit(s, mac, 20);
}

/** Answer requests until the other side leaves. Each request carries a proof made with the key. */
static void serve(int s)
{
	uint8_t mac[20], want[20];
	uint32_t n;

	while (!receive(s, &n, 4) && n && n <= CHUNK + 512 && !receive(s, mac, 20) && !receive(s, in + 4, n)) {
		memcpy(in, &in_seq, 4);
		in_seq++;
		hmac_sha1(session, 20, in, n + 4, want);
		if (ct_differs(mac, want, 20))
			return;
		last_contact = uptime();
		*(int *)out = command(in + 4, n, out + 4);
		if (transmit(s, out, *(int *)out + 4))
			return;
	}
}

static int read_key(const char *path, void *arg)
{
	char text[128], name[STORE_PATH + 16], *o;

	(void)arg;
	o = put(name, path);
	put(o - 8, "probe.ini");
	memset(text, 0, sizeof(text));
	file(0, name, text, sizeof(text) - 1);
	return !value(text, "key", key, sizeof(key)) && len(key) >= 32;
}

/** Find the address of the first network card that has one. */
static int address(void)
{
	int d, ip;

	for (d = 1; d < 4; d++) {
		ip = sys(76, 2 | d << 8 | 1 << 16, 0, 0, 0, 0);
		if (ip && ip != -1 && (ip & 0xffff) != 0xfea9)
			return ip;
	}
	return 0;
}

static void notify(int ip)
{
	char text[80], *o = put(text, "'Probe: this computer can be controlled at ");
	struct file_request q = { 7, 0, (uint32_t)text, 0, 0, 0, "/sys/@notify" };
	int i;

	for (i = 0; i < 4; i++)
		o = put(num(o, ip >> i * 8 & 255), i < 3 ? "." : "' -I");
	sys(70, (int)&q, 0, 0, 0, 0);
}

/** Without a probe.ini next to kolibri.img the program ends, and nothing listens. */
void main(void)
{
	static uint32_t stack[1024];
	uint8_t a[18] = { 2, 0, PORT >> 8, PORT & 255 };
	int i, s, c, ip, err;

	for (i = 0; i < 60 && !each_place(read_key, 0); i++)
		sys(5, 100, 0, 0, 0, 0);
	if (!key[0])
		return;
	sys(40, 0x80, 0, 0, 0, 0);
	sys(51, 1, (int)watch, (int)(stack + 1024), 0, 0);
	for (;;) {
		while (!(ip = address()))
			sys(5, 100, 0, 0, 0, 0);
		memcpy(a + 4, &ip, 4);
		s = sys(75, 0, 2, (int)0x80000001, 0, 0);
		if (s == -1 || net(2, s, a, 18, 0, &err) || net(3, s, (void *)2, 0, 0, &err)) {
			if (s != -1)
				sys(75, 1, s, 0, 0, 0);
			sys(5, 300, 0, 0, 0, 0);
			continue;
		}
		notify(ip);
		while (address() == ip) {
			c = accept(s);
			if (c == -1) {
				sys(5, 20, 0, 0, 0, 0);
				continue;
			}
			if (!greet(c))
				serve(c);
			sys(75, 1, c, 0, 0, 0);
			memset(session, 0, 20);
		}
		sys(75, 1, s, 0, 0, 0);
	}
}
