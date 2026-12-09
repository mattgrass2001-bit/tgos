

# ---- PROVER ADAPTATION 2 (prove/rerun/e2e_pcr8_adapt.py) ----------------------------------------------------------
# A real GRUB measures 'grub_cmd: linux <image> <args>' and then 'kernel_cmdline: <image> <args>' from the same argv; the
# fixed verifier pairs the two (label-independent PCR 8 grammar). log_with_cmdline() only rewrote kernel_cmdline, which
# no GRUB can produce, so rewrite the paired 'linux' command too (digest computed the way the genuine event's was).
_orig_log_with_cmdline = log_with_cmdline


def log_with_cmdline(cmdline_body: str) -> bytes:  # noqa: F811
    raw = _orig_log_with_cmdline(cmdline_body)
    log = tcg.parse(raw)
    out = []
    for ev in log.events:
        if ev.pcr == 8 and ev.type == tcg.EV_IPL and ev.data.startswith(b"grub_cmd: linux "):
            body = ev.data[len(b"grub_cmd: "):].rstrip(b"\x00")
            with_nul = ev.digests["sha256"] == hashlib.sha256(body + b"\x00").digest()
            assert with_nul or ev.digests["sha256"] == hashlib.sha256(body).digest()
            nb = b"linux " + cmdline_body.encode()
            payload = nb + (b"\x00" if with_nul else b"")
            ev = tcg.Event(ev.index, ev.pcr, ev.type, {n: hashlib.new(n, payload).digest() for n in ev.digests},
                           b"grub_cmd: " + nb + b"\x00")
        out.append(ev)
    return serialize(log_header(raw), out)
