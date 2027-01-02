/*
 * Set the clock from a time server once the network works. The clock shows the
 * time of the zone in the line timezone= of SETTINGS, or UTC without this line.
 * In a zone with summer time the program stays and changes the hour twice a year.
 */
#include "kos.h"
#include "zone.h"

#define SETTINGS "/sys/settings/system.ini"
#define QUARTER 900

#define SERVER "\4pool\3ntp\3org"
#define SINCE_1900 2208988800u
#define YEAR_2025 1735689600u
#define LONGEST_WAIT 6400
#define NETWORK_EVENT 0x200

static struct zone zone;

void *memset(void *to, int value, size_t n)
{
	void *start = to;

	__asm__ volatile("rep stosb" : "+D"(to), "+c"(n) : "a"(value) : "memory");
	return start;
}

void *memcpy(void *to, const void *from, size_t n)
{
	void *start = to;

	__asm__ volatile("rep movsb" : "+D"(to), "+S"(from), "+c"(n) : : "memory");
	return start;
}

static void wait(int hundredths)
{
	sys(5, hundredths, 0, 0, 0, 0);
}

static int now(void)
{
	return sys(26, 9, 0, 0, 0, 0);
}

/** Read a 32-bit number of a packet. */
static uint32_t read32(const uint8_t *p)
{
	return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3];
}

/** Find a network card with an address and a name server. Returns its number, or 0. Addresses that start with 169.254 do not count. */
static int card(void)
{
	int d, ip, dns;

	for (d = 1; d < 8; d++) {
		ip = sys(76, 2 | d << 8 | 1 << 16, 0, 0, 0, 0);
		dns = sys(76, 4 | d << 8 | 1 << 16, 0, 0, 0, 0);
		if (ip && ip != -1 && (ip & 0xffff) != 0xfea9 && dns && dns != -1)
			return d;
	}
	return 0;
}

/** Send a UDP packet and wait up to 3 seconds for the answer. Returns its size, or -1. */
static int ask(uint32_t ip, int port, const uint8_t *packet, int size, uint8_t *answer, int room)
{
	uint8_t to[18] = { 2, 0, port >> 8, port };
	int s = sys(75, 0, 2, 2, 0, 0), n = -1, start = now();

	if (s == -1)
		return -1;
	memcpy(to + 4, &ip, 4);
	if (sys(75, 4, s, (int)to, sizeof(to), 0) != -1 && sys(75, 6, s, (int)packet, size, 0) != -1)
		while ((n = sys(75, 7, s, (int)answer, room, 0x40)) <= 0 && now() - start < 300)
			wait(2);
	sys(75, 1, s, 0, 0, 0);
	return n > 0 ? n : -1;
}

/** Find the end of a name in a DNS packet. */
static int skip_name(const uint8_t *p, int at, int size)
{
	while (at < size && p[at] && p[at] < 0xc0)
		at += p[at] + 1;
	return at < size && p[at] ? at + 2 : at + 1;
}

/** Get the address of the time server. Returns 0 if there is no answer. */
static uint32_t find_server(int d)
{
	static const uint8_t name[] = SERVER;
	uint8_t p[512] = { 0 };
	int dns = sys(76, 4 | d << 8 | 1 << 16, 0, 0, 0, 0);
	int id = now(), at, size, count, length;
	uint32_t ip;

	if (!dns || dns == -1)
		return 0;
	p[0] = id >> 8;
	p[1] = id;
	p[2] = 1;
	p[5] = 1;
	memcpy(p + 12, name, sizeof(name));
	at = 12 + sizeof(name);
	p[at + 1] = 1;
	p[at + 3] = 1;
	size = ask(dns, 53, p, at + 4, p, sizeof(p));
	if (size < at + 4 || p[0] != (uint8_t)(id >> 8) || p[1] != (uint8_t)id || (p[2] & 0x80) == 0 || p[3] & 15)
		return 0;
	count = p[6] << 8 | p[7];
	at = skip_name(p, 12, size) + 4;
	while (count-- > 0) {
		at = skip_name(p, at, size);
		if (at + 14 > size)
			return 0;
		length = p[at + 8] << 8 | p[at + 9];
		if (p[at] == 0 && p[at + 1] == 1 && length == 4) {
			memcpy(&ip, p + at + 10, 4);
			return ip;
		}
		at += 10 + length;
	}
	return 0;
}

/** Write a number below 100 in the form that the clock uses. */
static int bcd(int v)
{
	return v / 10 << 4 | v % 10;
}

/** Set the clock to a number of seconds since 1970. */
static void set_clock(uint32_t t)
{
	static const uint8_t lengths[12] = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
	int days = t / 86400, second = t % 86400, year = 1970, month = 0, n;

	while (days >= (n = year % 4 ? 365 : 366)) {
		days -= n;
		year++;
	}
	while (days >= (n = lengths[month] + (month == 1 && year % 4 == 0))) {
		days -= n;
		month++;
	}
	sys(22, 1, bcd(days + 1) << 16 | bcd(month + 1) << 8 | bcd(year % 100), 0, 0, 0);
	sys(22, 0, bcd(second % 60) << 16 | bcd(second / 60 % 60) << 8 | bcd(second / 3600), 0, 0, 0);
}

static int from_bcd(int v)
{
	return (v >> 4 & 15) * 10 + (v & 15);
}

/** Read the clock as seconds since 1970. Reads again if the hour changed meanwhile. */
static uint32_t read_clock(void)
{
	int time, date;

	do {
		time = sys(3, 0, 0, 0, 0, 0);
		date = sys(29, 0, 0, 0, 0, 0);
	} while ((sys(3, 0, 0, 0, 0, 0) & 255) != (time & 255));
	return date_seconds(2000 + from_bcd(date), from_bcd(date >> 8), from_bcd(date >> 16)) +
	       from_bcd(time) * 3600 + from_bcd(time >> 8) * 60 + from_bcd(time >> 16);
}

/** Read the time zone from the settings of the system. */
static void read_zone(void)
{
	static char text[4096];
	struct __attribute__((packed)) { uint32_t fn, pos, high, size; void *data; char zero; const char *name; } f =
		{ 0, 0, 0, sizeof(text) - 1, text, 0, SETTINGS };
	char *value;

	sys(70, (int)&f, 0, 0, 0, 0);
	value = zone_find(text);
	zone_read(&zone, value ? value : "UTC0");
}

/** Change the hour when summer time starts or ends. Zones change at a full quarter of an hour. */
static void follow_summer_time(int offset)
{
	uint32_t utc;
	int next;

	while (zone.changes) {
		utc = read_clock() - offset;
		next = zone_offset(&zone, utc);
		if (next != offset) {
			set_clock(utc + next);
			offset = next;
			board("clock: summer time changed\r\n");
		}
		wait((QUARTER - utc % QUARTER) * 100);
	}
}

/** Ask the time server once. Returns 1 if the clock was set. */
static int sync(int d)
{
	uint8_t question[48] = { 0x23 }, p[48];
	uint32_t ip = find_server(d), t;
	int mark = now();

	if (!ip)
		return 0;
	memcpy(question + 40, &mark, 4);
	memcpy(question + 44, &ip, 4);
	if (ask(ip, 123, question, 48, p, 48) != 48)
		return 0;
	t = read32(p + 40) - SINCE_1900;
	if ((p[0] & 7) != 4 || p[0] >> 6 == 3 || !p[1] || p[1] > 15 || read32(p + 24) != read32(question + 40) ||
	    read32(p + 28) != read32(question + 44) || t < YEAR_2025)
		return 0;
	wait(100 - p[44] * 100 / 256);
	t++;
	set_clock(t + zone_offset(&zone, t));
	board("clock: set from the network\r\n");
	follow_summer_time(zone_offset(&zone, t));
	return 1;
}

/** The kernel sends the network event when a card, its link or its address changes. */
void main(void)
{
	int pause = 200, d;

	read_zone();
	sys(40, NETWORK_EVENT, 0, 0, 0, 0);
	for (;;) {
		while (!(d = card()))
			sys(10, 0, 0, 0, 0, 0);
		if (sync(d))
			return;
		if (sys(23, pause, 0, 0, 0, 0))
			pause = 200;
		else if (pause < LONGEST_WAIT)
			pause *= 2;
	}
}
