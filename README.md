# stopwatch-muse-gadget

Turn an **M5Stack StopWatch** dev kit (ESP32-S3) into a **Muse Gadget** using Meta's official [Muse Gadget SDK](https://github.com/facebookincubator/muse-gadget-sdk).

Pinned SDK commit: `1ed2f5a2947c51bb40540c769efc6a43d0131081` (upstream main, Dec 2026)
Toolchain: ESP-IDF v6.0.3 (exact)

> **Hardware status:** The StopWatch arrived and is running this firmware (Oct 21, 2026). Its USB
> serial port (`/dev/cu.usbmodem*`) worked out of the box, so the factory firmware needed no
> workaround. The factory flash is backed up (see step 3).

On top of the stock SDK, this repo adds:

- **Calls with Muse.** A long press of blue calls Muse, hands free, over the SDK's live voice call
  (`CONFIG_MUSE_REALTIME_VOICE`): you talk, Muse answers in its own voice, and a press hangs up.
- **A custom avatar.** A toy astronaut played as video clips, one per state
  (`avatar/character/`), drawn at 384 px. The older pixel-art astronaut is still there
  (`avatar/muse_pixel.c`, `AVATAR=pixel`).
- **A cleaner screen.** Black and white throughout: white Montserrat text on soft dark bands, and
  no battery or Wi-Fi on the face (`.hide_battery_ring`; both are in Settings): at 3 o'clock, a
  there's no state word, since the clips show the state.
  The rim icons and the top status line are gone, and a worn white painter's-tape "MOBOT" label sits
  across the top-left.
- **Battery savings.** Shorter sleep timeouts, plus an automatic power-off when the watch has been
  asleep on battery for a while.
- **Button-only wake.** While asleep, red wakes the watch, and holding blue wakes it and listens.
  Taps on the screen and a quick click of blue are ignored.

The SDK itself is a pinned clone outside the repo, in
`~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk`. `scripts/build.sh` applies `patches/*.patch` and copies
in the avatar before every build. Details: [Customizations](#customizations).

## Quickstart

Everything is scripted. Run these on the machine where the hardware will be attached (your Mac).

### 1. Install the toolchain

```bash
./scripts/install-idf.sh
```

Idempotent. Installs ESP-IDF v6.0.3 into `~/esp/esp-idf-v6.0.3` (esp32s3 support), separate from any other IDF install, and verifies `idf.py --version` prints `v6.0.3`. At the end it prints the export line for interactive use:

```bash
. "$HOME/esp/esp-idf-v6.0.3/export.sh"
```

### 2. Build

```bash
./scripts/build.sh
```

This does four things:

1. Clones the SDK at the pinned commit into `~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk`
   (override with `SDK_DIR`). It's outside `~/Documents` because iCloud syncs that folder, and
   offloaded SDK files mid-build and left conflict copies of `dependencies.lock`.
2. Applies every `patches/*.patch` to it. A patch that's already applied is skipped.
3. Copies the avatar into the SDK's custom-avatar slot: `avatar/character/muse_pixel.c` (the clip
   player), or `avatar/muse_pixel.c` (the pixel astronaut) with `AVATAR=pixel ./scripts/build.sh`.
   It also copies `avatar/tape.rgb565a8` into `components/muse/tape/`.
4. Runs `tools/muse/board.sh build stopwatch` from the SDK's `esp32/` directory.

`board.sh build stopwatch` sets the IDF target to `esp32s3` and
`SDKCONFIG_DEFAULTS="sdkconfig.defaults;devices/sdkconfig.muse;devices/sdkconfig.muse-m5stack-stopwatch"`.
The build directory is `build-muse-m5stack-stopwatch`, and the build log says
`Custom avatar: components/muse/avatar/muse_pixel.c` when it picks up the avatar.

You don't need the SDK token to build. The build only warns about the missing
token, which is expected (see `docs/token.md`).

If a patch fails to apply, the SDK checkout has local edits. `build.sh` stops and prints the
commands that discard them.

**One at a time.** `build.sh`, `flash.sh` and `save-patch.sh` hold a lock on the SDK checkout
(`muse-gadget-sdk.lock` next to it) while they work, because two builds in one checkout break each
other. A second one fails at once and says which script holds the lock, its process and when it
started. `LOCK_WAIT=600` makes it wait up to 10 minutes instead. A lock left by a process that's
gone is taken over.

### 3. Flash

```bash
./scripts/flash.sh            # auto-detects the serial port
./scripts/flash.sh /dev/cu.usbmodem1101   # or pass it explicitly
```

**On the first flash, the script backs up the 16 MB factory firmware** to
`backups/stopwatch-factory-<date>.bin` (`esptool --chip esp32s3 -p PORT read-flash 0 0x1000000 ...`)
and writes a `.sha256` checksum next to it before flashing. Later runs detect the existing backup and
skip straight to flashing, so you keep one golden copy of the factory image. Then it writes the
avatar clips (`avatar/character/anims.pack`, about 9.7 MB) to the `anims` partition (`0x630000`,
read from the SDK's partition table, refusing a pack that doesn't fit it),
skipping them when the chip already has them (`esptool verify-flash`), and flashes the firmware with
`tools/muse/board.sh flash stopwatch [PORT]`. The clips go first and leave the chip in its bootloader,
so the firmware flash resets it only once. A second reset a moment into booting can cut off the
watch's login refresh after Muse's server has issued a new token but before the watch has saved it,
and the next boot then unpairs it.

The `.sha256` file only proves the file hasn't changed since it was written. To prove the backup
matches the chip, compare it against the device before the first flash:

```bash
. "$HOME/esp/esp-idf-v6.0.3/export.sh"
python -m esptool --chip esp32s3 -p PORT verify-flash 0 backups/stopwatch-factory-*.bin
```

It should report `Verification successful (digest matched)`. This repo's backup,
`backups/stopwatch-factory-20261021-152942.bin`, passed that check. Checksum it again later with:

```sh
shasum -a 256 -c backups/stopwatch-factory-*.bin.sha256   # macOS
sha256sum -c backups/stopwatch-factory-*.bin.sha256       # Linux
```

Flashing leaves the settings storage (NVS) alone. Your SDK token, Wi-Fi and pairing all survive a
reflash.

### 4. Add the SDK token

Pick **one** of these:

- **Recommended:** send `>sdk_token=...` over serial after flashing. The device replies
  `@sdk_token ok` and restarts.
- Or bake it in with `idf.py menuconfig` (**ESP32 Device SDK** → **Muse Gadgets SDK token**), then rebuild and reflash.

Full details, precedence rules, and the never-commit policy: `docs/token.md`.

### 5. Pair

1. In the Muse app: **Settings → Devices → Developer mode**.
2. Join your trusted home Wi-Fi on both the phone and the device when prompted.
3. Hold the blue top-right button to call Muse. It wakes the watch too, if it's asleep.

The watch's light shows the pairing state:

| Light | Meaning |
| --- | --- |
| Orange, breathing | Ready to pair |
| Blue, breathing | Press the button to confirm |
| Green | Connected |

## Buttons

| Button | Position | Awake | Asleep |
| --- | --- | --- | --- |
| Blue | top-right | Hold to call Muse (a click shows an arrow at it: "Hold to talk"); in a call, a press hangs up | Hold: wakes it and calls Muse. Click: ignored |
| Yellow | top-left | Speaker on/off (**SPEAKER ON** / **SPEAKER OFF** on screen); in a call, hangs up | Ignored |
| Red | bottom-left | Click: power on/reset. Double-click: power off | Wakes the watch |

Touch works normally while the watch is awake. While it's asleep, taps and the yellow button are
ignored.

While the watch is asleep, a blue press shorter than 0.3 s is ignored, so it stays asleep. Hold it
and the watch wakes and calls Muse. The microphone is off while asleep, so wait for the screen to
show it's listening before you start talking.

Don't hold red for 2 s while the USB cable is plugged in: that puts the watch into download mode
(green light flashing, screen black). To get out, unplug it, double-click red to power off, then
click red once.

## Customizations

All SDK changes are in `patches/0001-stopwatch-customizations.patch`. The avatar is in
`avatar/character/` (the clips), with the pixel astronaut in `avatar/muse_pixel.c`.

### Avatar

The avatar is a toy astronaut (`avatar/character/astronaut.jpg`) played as video clips, one per
state. `avatar/character/muse_pixel.c` replaces the SDK's pixel renderer behind the same
`muse_pixel.h` API, so the UI around it is unchanged.

- **Clips:** `avatar/character/clips/` holds the `.mp4`s (16:9, the character centred on black),
  made from the prompts in `avatar/character/ANIMATION_PROMPTS.md`: all but wake and error start
  and end on one neutral front pose, so any clip cuts into any other. Listening is also the idle
  loop; every two loops of it while idle, bubbles or juggling plays once, in turn. Speaking, thinking,
  happy (`[face-joy]`, a hop), sad (a head shake) and goodbye (a wave into sleep, cut at 3.8 s to
  hold asleep) as before. One clip changing into another goes through a poof: a white ring
  flashing out from the character with eight sparkles over 0.3 s, over the three-frame fade
  (Mobot's puff of magic smoke, without the smoke: LVGL circles, nothing stored). Waking is the
  set's stretch and yawn, held on its neutral end, and error
  is the head shake looped: every clip is from the one set now, so none cuts into another with a
  jump (the old wake and error clips, drawn apart, did).
- **Tapping the character** waves back: goodbye's wave (0.7 s in, for 1.5 s), held on its last
  frame until the tap reaction ends (`CLIP_WAVE` in `avatar/character/muse_pixel.c`).
- **Packing:** `python3 avatar/character/make_anims.py` (needs ffmpeg and Pillow,
  `avatar/requirements.txt`) crops each clip to its centre square at 256 px at the clip's own
  frame rate (speaking 24 fps; joy, sad and thinking 15; nod, goodnight and wake 12; the calm
  loops 8-10), makes the near-black background true black, sharpens it a little, scales each to
  the listening clip's size, and cuts still frames off the one-shots. It writes
  `avatar/character/anims.pack` (version 2: a clip count and each clip's fps; baseline JPEGs at
  quality 85 plus an index, 9.70 MB) and refuses one that won't fit the 9.81 MB partition; the
  format is in the script's docstring. All 13 clips at 24 fps would need 14 MB. `avatar/quality-options.png` compares the sizes and qualities tried.
- **On the watch:** the pack lives in its own `anims` flash partition
  (`esp32/partitions_stopwatch.csv`: 3 MB app slots, then `anims` from `0x630000` to the end of the
  16 MB flash, 9.81 MB; the firmware is about 2.5 MB). Without the partition, or before `flash.sh` has written it, the avatar stays
  black and the log says why.
- **Playback:** the UI ticks every 42 ms (`.frame_ms = 42`, 24 Hz), one tick per frame. A
  background task decodes the next frame with Espressif's SIMD JPEG decoder (`esp_new_jpeg`, about
  22 ms a frame) into a second buffer, so the tick only swaps buffers. The decoder's stack and its
  tables are in PSRAM (the clip player supplies `esp_new_jpeg`'s allocators, preferring PSRAM),
  so it takes no internal RAM, which Wi-Fi, TLS and BLE run short of. `docs/internal-ram.md` has
  where the rest goes and the fixes that keep the low point near 18K. The decoder also finds the
  box of pixels that changed, and only that box is redrawn (`muse_pixel_dirty()`, a hook the patch
  adds to `muse_pixel.h`; other avatars keep the UI's own per-cell check). The 256 px frame is
  scaled 3:2 to the 384 px canvas by repeating and averaging pixels (each pair a, b becomes
  a, (a+b)/2, b), which needs no multiplies.
- **Clip changes:** the new clip fades in over its first three frames (125 ms), blended 3/4, 1/2
  and 1/4 with a still of the last frame shown. The decoder copies that still into a third 128 KB
  PSRAM buffer at the change and blends it into each decoded frame, two pixels at a time with the
  same no-multiply averaging. Fading from the old clip still moving would take two decodes a frame,
  more than the 42 ms tick. Starting the new clip at its best-matching frame instead was tried and
  barely helps, since the clips' poses differ too much.
- **Timing:** the log reports decode and tick times once after boot (`muse_anim: ... frames decode
  in ...`, which includes any blending, and `... ticks at ... ms apart`).
- **Preview:** `avatar/character/preview.gif` shows every clip.

**The pixel astronaut.** `avatar/muse_pixel.c` draws the same character as 64 px pixel art (white
helmet, orange visor rim, cyan antennae, orange suit). Build it with `AVATAR=pixel
./scripts/build.sh`. `avatar/preview.png` shows one frame of every state, and
`avatar/size-options.png` the screen sizes compared. To preview changes without the watch:

```bash
cd ~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk/esp32
python3 tools/muse/make_gifs.py --src "$OLDPWD/avatar/muse_pixel.c" /tmp/avatar_gifs   # needs Pillow
```

The board file sets `.avatar_px = 384` (6× the 64 px grid), which leaves room for the tape label
and the text. A canvas taller than the space above the captions is kept on screen, and the level
meter and captions draw over its lower rows (`muse_ui.c`). `.avatar_dy = 60` then moves it 60 px
down, so the helmet and antennae clear the tape. `avatar/position-options.png` compares the
offsets that were considered.

### Battery and sleep

| Setting | Stock SDK | This repo | Where to change it |
| --- | --- | --- | --- |
| Auto-sleep (screen off when idle) | 2 min | 30 s | Settings → Sleep |
| Wi-Fi nap (asleep on battery) | after 2 min | after 30 s | `WIFI_NAP_MS` in `muse_input.c` |
| Auto power-off (asleep on battery) | none | 30 min | Settings → Sleep: Never, 10 min, 30 min, 1 h, 4 h |

While asleep on battery, the watch also does the following (stock SDK behaviour):

- The display pauses.
- The audio rails switch off.
- The CPU drops to the crystal clock and light-sleeps.

**Wi-Fi nap.** During a Wi-Fi nap, Muse can't push anything to the watch. The first talk after
waking takes a moment while Wi-Fi reconnects.

**Auto power-off.** Auto power-off cuts the main power rail through the power-management chip.
Press the red button to turn the watch back on. It never powers off on USB power, or while a voice
note recorded offline is still waiting to send.

**Not enabled: CPU power-down in light sleep.** It would save more, but needs 8.5 KB of internal
RAM that Wi-Fi can't spare on this board. The SDK's StopWatch overlay leaves it off for that
reason.

**The mic is unchanged.** While the screen is on, or on USB power, the mic keeps the last 320 ms of
audio in a memory-only ring buffer. That way the first word isn't clipped when you press talk.
Nothing leaves the watch until you hold the blue button.

### Screen

**Battery and Wi-Fi ring.** A ring at 2 o'clock with the Wi-Fi symbol inside, above where reply
text starts. It's hidden while the pairing arrow shows, since that points the same way. Charm
hides it for good (`.hide_battery_ring`: a clear face, battery and Wi-Fi in Settings).

- **Charge:** the ring's fill on a dark grey track. White above 30%, yellow from 15 to 30%, red
  below 15%, green while charging. Full on USB is white (the charger keeps topping up at 100%).
- **Wi-Fi symbol:** steady when connected, blinking while joining.
- **Updates:** once a second. The ring is hidden when the watch can't read the battery.
- **Code:** the board places it (`.battery_ring = { LV_ALIGN_CENTER, 156, -90 }`). Setting it also
  hides the SDK's top status line (Wi-Fi, Bluetooth and battery text).

**Dots and ticks instead of status lines.** With `.listen_dots = true`, the voice task's status
lines become marks in the caption's place (`MUSE_CAPTION_DOTS` and `MUSE_CAPTION_SENT` in
`muse_state.h`, drawn in `muse_ui.c`), on the same dark scrim as the captions. They are drawn as
shapes, not set in a font:

- **Listening and sending:** three round white dots that build up, one, two, three, 0.4 s each. The
  level meter and the live transcript are hidden.
- **The mic is on:** while the watch records, the edge ring is a whole circle that follows your
  voice, 30% lit in silence and brighter as you speak (its opacity moves in steps of 16, so a
  steady voice doesn't redraw it), and a small yellow dot shows up and to the left of the battery
  ring. Both go when recording stops. The mic's 320 ms pre-roll buffer, kept in memory while the
  screen is on, doesn't light them: nothing is sent until you talk.
- **Note sent to Muse:** a white tick on a round scrim, for a second; then the dots again until
  Muse's reply arrives.
- **Muse's reply, errors and short messages** ("Speaker on") stay as words.

The level meter, shown on boards without `.listen_dots`, is 14 round dots in the state's colour.

**Replies get the screen.** With `.big_reply = true`, the character stays full size through the
dots and tick, and once Muse's reply text arrives it shrinks to the top centre and the text takes
the rest of the circle: pages of 29 × 6 (up from 13 × 3 while speaking), whether the reply is heard
or only read. The layout picks the widest page that still has 6 lines, centres the text, and the
scrim hugs it. Pages are cut by letter count, so the columns are counted in "o"s rather than M's,
which lets lines run nearly the width of the screen (`avatar/reply-layout-mockup.png`).

**Pairing prompt.** With `.pair_arrow = true`, when the Muse app asks for the talk button, a white
arrow points at the blue button from just inside the rim, with "Press to pair" under it
(`avatar/pair-arrow-mockup.png`). The six-digit passkey still shows on its card.

**No page dots.** `.hide_page_dots = true` drops the two dots at the bottom that mark the main
screen and settings; settings are a swipe left.

**Hidden rim icons.** `.hide_rim_hints = true` hides the mic, speaker and power icons beside the
buttons. The yellow button still briefly shows "Speaker on" or "Speaker off".

**Text.**

- **Font:** replies and captions use Montserrat 20 (`caption_font()`). For characters Montserrat
  lacks, it falls back to the pixel font.
- **State word:** hidden (`.hide_state_label = true`), since the clips show what the watch is doing.
  Without it, "Listening", "Thinking" and so on are in white Montserrat Bold 20
  (`components/muse/fonts/muse_font_bold_20.c`, made with `lv_font_conv`, SIL OFL).
- **Sentence case:** all-caps states and status lines are shown in sentence case ("SPEAKER ON"
  becomes "Speaker on"; `sentence_case()`). Muse, Wi-Fi and USB keep their capitals. Muse's replies
  are left as written.
- **Scrim:** a soft dark band (black, 70% opaque, rounded) sits behind the state word, captions
  and replies, so white text reads clearly over the white helmet.
- **Colours:** black and white. Captions, page dots and the settings pages' switches, sliders and
  buttons are white or grey rather than violet. The edge ring is white on a dark grey track: faint
  while listening and replying, solid while Muse works on a reply (a full circle rather than a
  spinner, with `.listen_dots`). The level meter, where shown, takes each state's colour from the
  astronaut's suit (`ACCENT` in `avatar/character/muse_pixel.c`).

**Tape label.** `.tape_label = true` draws "MOBOT" on worn white painter's tape across the
top-left: grime, smudges, rubbed marker, and the **build number** in blue ballpoint, like
`#28·23·10` (build 28, made 23 Oct). It's one image drawn over everything, like tape on the glass.
The tape, the battery ring (on boards that show it) and the voice's bubble are hidden on the
settings pages.

- **Build number:** `#N` is the number of commits on the branch, with a `+` when `patches/`,
  `avatar/` or `scripts/` have uncommitted changes, so a test build can't pass for a committed one.
  `build.sh` writes it, with the commit and the time, to the SDK's `components/muse/tape/build_id.h`
  and redraws the tape with it for every build. The firmware logs it at boot
  (`MOBOT build #28 (96046bc, built …)`) and the settings page shows it
  (`MOBOT #28 (96046bc) - <IP>`), in place of the SDK's placeholder version 999.0.0.
- **Redrawing needs** [uv](https://docs.astral.sh/uv/) (for Pillow) and Permanent Marker
  (Apache 2.0, Google Fonts), which `build.sh` downloads once to
  `~/Library/Caches/stopwatch-muse-gadget/fonts/` and checks against a pinned SHA-256. Without
  them, the build uses the committed `avatar/tape.rgb565a8` and the number is only in the log and
  settings.
- **Files:** `avatar/make_tape.py` (with `avatar/tape_art.py`) draws the tape; `--note` sets the
  ballpoint text, and `--out`/`--preview` where it goes. `avatar/tape.rgb565a8` and `tape.png` are
  the committed fallback, with the original "A7·22·10·K" note. By hand:
  `python3 avatar/make_tape.py FONTS_DIR --note "#28·23·10"`.

### Talking: calls with Muse

- **A long press of blue** (0.5 s, with a buzz) calls Muse over the SDK's live voice call
  (`muse_voice_call.cpp`, turned on by `CONFIG_MUSE_REALTIME_VOICE=y` in
  `devices/sdkconfig.muse-m5stack-stopwatch`). It says "Connecting to Muse..." and goes live in
  about a second; then you talk and Muse answers in its own voice. A click only shows the hint.
- **It ends** on a press of blue or yellow, when Muse ends it, or after 45 s with nothing said or
  played (`MUSE_REALTIME_VOICE_IDLE_S`), 15 minutes at most. Why it ended ("Call ended", "Muse
  ended the call") shows for 5 s, then goes.
- **Turn taking:** the board has no echo canceller, so the call is half duplex: the mic is shut
  while Muse is talking and for 0.3 s after, and you talk when it's done.
- **On screen:** what Muse heard, then its words as it says them. They go 2 s after its voice stops
  (`CALL_WORDS_LINGER_US` in `muse_voice.c`); a shorter pause between its sentences keeps them.
- **Speaker boost** (Settings > Speaker boost): Off, Medium (+9 dB, the default) or High (+12 dB).
  Muse's voice goes through a 250 Hz low cut, that boost and a 3 ms look-ahead limiter at
  -1 dBFS (`muse_audio_write_chained`). High clicks on loud words through the small speaker.
- **Charm's buttons stay as they are:** the SDK's StopWatch call swaps talk to yellow; Charm keeps
  blue (the board's `talk_button`), and the Sound page's "Voice notes" switch is hidden, since a
  long press is always a call.
- **Testing it end to end:** `uv run --no-project --with pyserial python scripts/e2e_call.py
  [PORT]` makes one call (about 40 s): the long press calls Muse, the call goes live, a press hangs
  up, no audio is dropped, RAM holds and the log has no errors. `--all` adds a click (no call) and
  a call straight after a reboot. Speech can't be fed into a call over serial, so what Muse hears
  and says is for a person to check. The log is in `/tmp/e2e_call.log`.

### Wake

The board file sets `.power_wakes_only = true`. While asleep, touch and the yellow button are
ignored. Red wakes the watch. Holding blue for 0.3 s wakes it and calls Muse, and a
shorter click is ignored (`HOLD_WAKE_MS` in `muse_input.c`). A pairing prompt or an image from Muse still wakes the
screen.

## Repo layout

```
stopwatch-muse-gadget/
├── README.md             # this file
├── .gitignore            # build output, SDK checkout, sdkconfig, backups, secrets
├── scripts/
│   ├── install-idf.sh    # ESP-IDF v6.0.3 install (idempotent)
│   ├── build.sh          # clone pinned SDK, apply patches + avatar, build stopwatch firmware
│   └── flash.sh          # factory backup + flash + avatar clips
├── patches/
│   └── 0001-stopwatch-customizations.patch   # calls, screen, battery, wake
├── avatar/
│   ├── character/        # the default avatar: the astronaut as video clips
│   │   ├── muse_pixel.c  # the clip player (stands in for the pixel renderer)
│   │   ├── make_anims.py # packs clips/*.mp4 into anims.pack
│   │   ├── anims.pack    # what flash.sh writes to the "anims" partition
│   │   ├── clips/        # one .mp4 per state
│   │   ├── astronaut.jpg # the character's reference image
│   │   └── preview.gif   # every clip
│   ├── muse_pixel.c      # the pixel-art astronaut (AVATAR=pixel)
│   ├── preview.png       # every state, enlarged
│   ├── battery-preview.png  # the battery ring at 85%, 25%, 8% and charging
│   ├── size-options.png  # on-screen size options compared
│   ├── make_tape.py      # generates the MOBOT tape label (with tape_art.py)
│   ├── tape.rgb565a8     # the tape label the firmware embeds
│   ├── tape.png          # ...and a preview of it
│   ├── status-mockup.png # the battery ring's states, mocked up
│   ├── position-options.png # the character 0–60 px lower under the tape
│   ├── quality-options.png  # clip sizes and JPEG qualities compared
│   ├── pair-arrow-mockup.png # the pairing prompt's arrow at the blue button
│   ├── reply-layout-mockup.png # a reply page with the character small at the top
│   ├── requirements.txt  # Python packages for the avatar tools (Pillow)
│   └── *-options.png, *-sample.png  # mockups from choosing fonts and the tape
├── docs/
│   ├── plan.md           # project plan and status
│   ├── internal-ram.md   # where the StopWatch's internal RAM goes, and the fixes that won it back
│   ├── infra.md          # build, flash and test infrastructure to improve, ranked
│   └── token.md          # the SDK token: how to set it, never-commit rules
└── backups/              # factory flash backup (gitignored)
```

The SDK checkout isn't in the repo: `build.sh` clones it into
`~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk`, pinned at
`fa073045a5572a8e3367fae142c1b7a7c554f222` and patched. `SDK_DIR=$PWD/.sdk/muse-gadget-sdk` still
puts it in the repo (gitignored), but inside `~/Documents` iCloud gets in the way.

### Changing the SDK patch

Edit the files in the SDK checkout (`~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk`),
build and test, then save the patch:

```bash
./scripts/save-patch.sh
```

It includes every new file under `esp32/components/muse/` (except `tape/`, which `build.sh` copies
in) and `esp32/partitions_stopwatch.csv`, so a new file needs no list. It checks that the patch
applies to a clean checkout of the pinned commit, and scans it for keys: the shapes of a Google or
xAI key or an SDK token, and the copies saved in `~/.config/stopwatch/` (`docs/token.md`). It
replaces `patches/0001-stopwatch-customizations.patch` only if every check passes.

A new file elsewhere in the SDK still needs `git -C <SDK> add -N <file>` before the script runs,
and `git -C <SDK> reset -q <file>` after. Read the diff before committing (`docs/token.md`,
"Never-commit checklist").

### Moving to a newer SDK

The patch was carried from `fa07304` to `1ed2f5a` (330 upstream commits, Dec 2026) like this:
commit the patch on the old pin in a git worktree of the SDK checkout, cherry-pick that commit
onto the new upstream commit in a second worktree, resolve the conflicts there, then pin the new
commit in `scripts/lib/common.sh`, reset the SDK checkout clean, apply the merged patch, build, and
save it with `save-patch.sh`. Upstream's own README names the ESP-IDF release it needs (v6.0.3 from
`1ed2f5a`): `build.sh`, `flash.sh` and `install-idf.sh` all pin that version.

What changed for Charm with `1ed2f5a`: talk stays on blue, and upstream's wake word, BLE gadget
audio and its v1.0 home screen stay off. Upstream's realtime voice call is on since Dec 6, 2026: it
is how Charm talks to Muse (see Talking). New from upstream: a short haptic buzz when a hold
passes the talk threshold (Settings, Haptics), a Display page with a text size (Charm starts at
Medium, Montserrat 20, its old reply size), and voice notes that carry the gadget's `node_id`.
Upstream's red mic ring (along the screen's edge whenever the mic captures) is off on Charm: the
board's `no_mic_ring` leaves it unpainted, while capture is still tracked (it keeps the screen
awake).

## Safety notes

- **Back up the factory firmware before the first flash.** `scripts/flash.sh` does this
  automatically (`backups/stopwatch-factory-<date>.bin` + `.sha256`), but verify it against the chip
  (step 3) and copy the backup somewhere safe (not just the repo, and definitely not an
  unencrypted external drive). `*.bin` files are gitignored on purpose.
- **Keys never go into git.** That covers the SDK token, in files, commit messages and pasted
  logs, even though this repo is private. See `docs/token.md`.
- **Pair only on trusted Wi-Fi.** Your home network, not café or hotel networks. The Muse app pairs
  the gadget in developer mode over the same network.
- **NVS encryption is deferred.** Enabling it can burn ESP32-S3 eFuses, which is irreversible, so
  first-light runs without it. Revisit before any long-term deployment.

## Troubleshooting

- **`idf.py` not found:** run `./scripts/install-idf.sh`, or set `IDF_EXPORT` to your v6.0.3
  `export.sh`.
- **No serial port:** plug the StopWatch in over USB-C and rerun `./scripts/flash.sh`. On macOS it
  shows up as `/dev/cu.usbmodem*` (note the `cu.` prefix). If it still doesn't appear, try another
  USB-C cable: charge-only cables have no data lines.
- **Token warning at build time:** expected. The build succeeds without a token.
- **No sound at all:** change the volume in Settings. If you hear the beep, the speaker works.
- **Patch doesn't apply:** the SDK checkout has local edits. Follow the commands `build.sh` prints,
  or delete `~/Library/Caches/stopwatch-muse-gadget/muse-gadget-sdk` and rebuild.
- **`... is in use`:** another build or flash holds the SDK checkout. The message names it. Wait,
  or set `LOCK_WAIT`. If that process is gone, the next run takes the lock over.
- **Serial port permissions on Linux:** `pip install esptool` gives the serial port the permissions
  it needs on some setups.
