/*
 * Prints the current WiFi signal strength in dBm, parsed from "iw dev <iface> link".
 *
 * Usage: ./rssi_reader [interface]   (default: wlan0)
 * Exit codes: 0 = ok, 1 = bad interface / iw failed, 2 = no signal found
 */

#include <ctype.h>
#include <stdio.h>
#include <string.h>

/*
 * The interface name ends up inside a shell command, so only allow the
 * characters real interface names use (e.g. "wlan0", "wlp2s0", "wlx_ab-1").
 * Anything else, like "wlan0; rm -rf ~", is rejected.
 */
static int is_valid_iface(const char *iface) {
    if (*iface == '\0') {
        return 0;
    }
    for (const char *c = iface; *c != '\0'; c++) {
        if (!isalnum((unsigned char)*c) && *c != '_' && *c != '-') {
            return 0;
        }
    }
    return 1;
}

int main(int argc, char *argv[]) {
    const char *iface = (argc > 1) ? argv[1] : "wlan0";

    if (!is_valid_iface(iface)) {
        fprintf(stderr, "Error: invalid interface name '%s'\n", iface);
        return 1;
    }

    char command[128];
    int written = snprintf(command, sizeof(command), "iw dev %s link", iface);
    if (written < 0 || (size_t)written >= sizeof(command)) {
        fprintf(stderr, "Error: interface name too long\n");
        return 1;
    }

    FILE *fp = popen(command, "r");
    if (fp == NULL) {
        fprintf(stderr, "Error: failed to run '%s'\n", command);
        return 1;
    }

    char line[256];
    int found = 0;
    int signal_dbm = 0;

    while (fgets(line, sizeof(line), fp) != NULL) {
        /* Typical line looks like: "    signal: -47 dBm" */
        char *pos = strstr(line, "signal:");
        if (pos != NULL && sscanf(pos, "signal: %d dBm", &signal_dbm) == 1) {
            found = 1;
            break;
        }
    }

    /* Non-zero means iw itself failed (e.g. no such interface) */
    int iw_status = pclose(fp);

    if (!found && iw_status != 0) {
        fprintf(stderr, "Error: '%s' failed (does interface %s exist?)\n",
                command, iface);
        return 1;
    }
    if (!found) {
        fprintf(stderr,
                "Error: no 'signal:' line found (is %s connected to a network?)\n",
                iface);
        return 2;
    }

    printf("%d\n", signal_dbm);
    return 0;
}
