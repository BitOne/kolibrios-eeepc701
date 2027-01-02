/* Compare app/zone.h with the C library. Usage: gcc -O2 -Wall -Wextra -o zone zone.c && ./zone */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../app/zone.h"

int main(void)
{
	static const char *const zones[] = { "UTC0", "CET-1CEST,M3.5.0,M10.5.0/3", "GMT0BST,M3.5.0/1,M10.5.0", "EST5EDT,M3.2.0,M11.1.0",
		"NST3:30NDT,M3.2.0,M11.1.0", "IST-5:30", "<+0545>-5:45", "AEST-10AEDT,M10.1.0,M4.1.0/3", "<+1030>-10:30<+11>-11,M10.1.0,M4.1.0",
		"<-03>3", "EET-2EEST,M3.5.0/3,M10.5.0/4", "<-04>4<-03>,M9.1.6/24,M4.1.6/24", "IST-1GMT0,M10.5.0,M3.5.0/1" };
	long checks = 0, bad = 0;
	char text[] = "[system]\r\nlanguage=en\r\ntimezone=CET-1CEST,M3.5.0,M10.5.0/3\r\n[x]\r\n", none[] = "[system]\r\n;timezone=X\r\n", empty[] = "timezone=\r\n", *found = zone_find(text);

	for (unsigned i = 0; i < sizeof(zones) / sizeof(*zones); i++) {
		struct zone z;

		setenv("TZ", zones[i], 1);
		tzset();
		zone_read(&z, zones[i]);
		for (uint32_t t = 1735689600u; t < 4070908800u; t += 1800 - 1 + t % 3, checks++) {
			time_t moment = t;
			struct tm tm;
			uint32_t back;

			localtime_r(&moment, &tm);
			back = zone_utc(&z, t + zone_offset(&z, t));
			if (tm.tm_gmtoff != zone_offset(&z, t) || (back != t && labs((long)back - t) != abs(z.summer - z.standard)))
				if (bad++ < 5)
					printf("%s %u: %d, not %ld, back %d\n", zones[i], t, zone_offset(&z, t), tm.tm_gmtoff, (int)(back - t));
		}
	}
	bad += !found || strcmp(found, zones[1]) || zone_find(none) || zone_find(empty);
	printf("%ld checks, %ld wrong\n", checks, bad);
	return bad != 0;
}
