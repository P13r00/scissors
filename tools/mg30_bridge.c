// ALSA seq bridge: exposes a user client+port named exactly "NUX MG-30" so Wine shows
// the winmm device name "NUX MG-30" (as on Windows), and forwards both directions to the
// kernel MG-30 port. Optional: logs every SysEx (hex, timestamped) to a file.
// Build: gcc -O2 -o tools/mg30_bridge tools/mg30_bridge.c -lasound
// Run:   tools/mg30_bridge [logfile]      (Ctrl-C to stop)
#include <alsa/asoundlib.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static volatile int run = 1;
static void stop(int s) { (void)s; run = 0; }

static void logsx(FILE *f, const char *dir, const unsigned char *p, unsigned n) {
    if (!f) return;
    struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    fprintf(f, "%ld.%06ld %s %u ", (long)ts.tv_sec, ts.tv_nsec / 1000, dir, n);
    for (unsigned i = 0; i < n; i++) fprintf(f, "%02x", p[i]);
    fputc('\n', f); fflush(f);
}

int main(int argc, char **argv) {
    snd_seq_t *seq;
    if (snd_seq_open(&seq, "default", SND_SEQ_OPEN_DUPLEX, 0) < 0) { perror("seq"); return 1; }
    snd_seq_set_client_name(seq, "NUX MG-30");
    int me = snd_seq_client_id(seq);

    // find the kernel MG-30 client
    int dev = -1;
    snd_seq_client_info_t *ci; snd_seq_client_info_alloca(&ci);
    snd_seq_client_info_set_client(ci, -1);
    while (snd_seq_query_next_client(seq, ci) >= 0) {
        if (snd_seq_client_info_get_type(ci) == SND_SEQ_KERNEL_CLIENT &&
            strncmp(snd_seq_client_info_get_name(ci), "NUX MG-30", 9) == 0) {
            dev = snd_seq_client_info_get_client(ci); break;
        }
    }
    if (dev < 0) { fprintf(stderr, "MG-30 kernel client not found\n"); return 1; }

    int port = snd_seq_create_simple_port(seq, "NUX MG-30",
        SND_SEQ_PORT_CAP_READ | SND_SEQ_PORT_CAP_SUBS_READ |
        SND_SEQ_PORT_CAP_WRITE | SND_SEQ_PORT_CAP_SUBS_WRITE | SND_SEQ_PORT_CAP_DUPLEX,
        SND_SEQ_PORT_TYPE_MIDI_GENERIC | SND_SEQ_PORT_TYPE_APPLICATION);
    // Private port subscribed to the MG-30 input: kernel MIDI ports only open their rawmidi
    // output while subscribed, so direct sends to dev:0 fail with ENODEV.
    int oport = snd_seq_create_simple_port(seq, "to device",
        SND_SEQ_PORT_CAP_READ | SND_SEQ_PORT_CAP_NO_EXPORT, SND_SEQ_PORT_TYPE_APPLICATION);
    if (port < 0 || oport < 0 || snd_seq_connect_from(seq, port, dev, 0) < 0 ||
        snd_seq_connect_to(seq, oport, dev, 0) < 0) { fprintf(stderr, "port/connect failed\n"); return 1; }
    snd_seq_set_client_pool_output(seq, 4096);
    snd_seq_set_output_buffer_size(seq, 1 << 20);
    snd_seq_set_input_buffer_size(seq, 1 << 20);

    FILE *lf = argc > 1 ? fopen(argv[1], "a") : NULL;
    fprintf(stderr, "bridge %d:%d <-> MG-30 %d:0 ready%s\n", me, port, dev, lf ? " (logging)" : "");
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_handler = stop;  // no SA_RESTART
    sigaction(SIGINT, &sa, NULL); sigaction(SIGTERM, &sa, NULL);

    unsigned long nin = 0, nout = 0;
    while (run) {
        snd_seq_event_t *ev = NULL;
        int r = snd_seq_event_input(seq, &ev);
        if (r < 0 || !ev) { if (r == -EINTR) break; continue; }
        if (ev->type == SND_SEQ_EVENT_PORT_SUBSCRIBED || ev->type == SND_SEQ_EVENT_PORT_UNSUBSCRIBED) continue;
        int from_dev = ev->source.client == dev;
        if (ev->type == SND_SEQ_EVENT_SYSEX)
            logsx(lf, from_dev ? "IN " : "OUT", ev->data.ext.ptr, ev->data.ext.len);
        if (from_dev) { snd_seq_ev_set_source(ev, port); nin++; }
        else { snd_seq_ev_set_source(ev, oport); nout++; }
        snd_seq_ev_set_subs(ev);
        snd_seq_ev_set_direct(ev);
        int w = snd_seq_event_output_direct(seq, ev);
        if (w < 0) fprintf(stderr, "forward %s failed: %s\n", from_dev ? "in" : "out", snd_strerror(w));
    }
    fprintf(stderr, "stopped: %lu events in, %lu out\n", nin, nout);
    if (lf) fclose(lf);
    snd_seq_close(seq);
    return 0;
}
