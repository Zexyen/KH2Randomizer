# KH2Randomizer

A seed generator for the Kingdom Hearts II Final Mix randomizer. This is a sequel to
[tommadness's KH2Randomizer](https://github.com/tommadness/KH2Randomizer), with a new UI that works with a mouse, touch
or a controller, much faster seed generation, and no need to extract the game first for most features.

![The Locations section of the new UI](docs/seed-generator-screenshot.png)

[Download the latest release](https://github.com/Zexyen/KH2Randomizer/releases/latest) (Linux only for now, there's no
Windows download yet). The original's [website](https://tommadness.github.io/KH2Randomizer/) still covers setting up the
game, hint systems and most settings, but its download links and generator screenshots are for the original.

## What's different from the original

This compares 4.0.1 with 3.3.4, the original's latest release.

| | Original (3.3.4) | This version (4.0.1) |
|---|---|---|
| **Layout** | Menu bar, a row of tabs and pop-up windows | Sections in a list on the left, everything opens inside one window |
| **Input** | Mouse and keyboard | Mouse, keyboard, touch or a controller |
| **Typing without a keyboard** | Not supported | On-screen keyboard |
| **Help** | Tooltips when you hover over a setting | A bar along the bottom that describes the selected setting |
| **Game files for cosmetics** | Need a full OpenKH extraction | Read from the installed game with [Keyhole](https://github.com/Zexyen/Keyhole), or from an OpenKH extraction if you have one |
| **Installing a PC seed** | Add the zip to OpenKH Mods Manager and build it | Same, or installed for you if Keyhole is set up in the game folder |
| **Puzzle pieces** | Always vanilla | Can be randomized* |
| **Battle levels** | Can be randomized | Can also be made to increase with each visit* |
| **Attack data randomization** | Damage, knockback, multi hit, revenge value and element | Also HP gain and Drive gain* |
| **Random settings** | Doesn't pick co-op hint settings | Can pick co-op hint settings too* |
| **Windows download** | Yes | Not yet |

\* These were made by tommadness, zaktherobot and Kareking for the original's 3.4.0 beta, which hasn't been released.

Seeds can only be shared between people on the same version, so everyone in a race or co-op game needs to use the same
generator.

### New UI

Both of these are the same settings in a 1280x800 window, which is the size of a Steam Deck's screen.

| Original (3.4.0 beta) | This version |
|---|---|
| ![The original UI, with scroll bars and some tabs cut off](docs/readme/original-ui.png) | ![The new UI, with every world visible](docs/seed-generator-screenshot.png) |

Gamescope, which runs game mode on a Steam Deck, only shows one window at a time. Dialogs, drop-downs and file pickers
are now panels inside the main window, so none of them get lost behind it. The old menu bar is now the
**Presets & System** section.

### Controller and touch

Plug in a controller and the bar at the bottom shows what each button does. Rows are big enough to tap, and pages scroll
by dragging.

![The Hints section with controller buttons along the bottom](docs/readme/controller.png)

| Button | What it does |
|---|---|
| D-pad or left stick | Move around |
| A | Choose or change |
| B | Go back |
| X | Generate a seed |
| Y | Show the full help for a setting |
| L1 / R1 | Switch sections |
| L2 / R2 | Switch tabs |

On a PlayStation controller, A is cross, B is circle, X is square and Y is triangle.

Text fields bring up an on-screen keyboard when you use touch or a controller.

![The on-screen keyboard](docs/readme/keyboard.png)

### No extraction needed

Music, texture recolors and other cosmetics that use the game's own files used to need the whole game extracted with
OpenKH. Now you choose **Presets & System > Setup > Find Game Folder**, and only the files that are needed get copied out
of the installed game. If OpenKH already knows where your game is, you can skip that step.

If Keyhole is set up in the game folder, the generator also offers to install PC seeds there, with nothing to build in
OpenKH Mods Manager.

### Faster

| | Before | Now |
|---|---|---|
| Making a seed (average) | about 4 s | about 0.4 s |
| Opening the generator | 1.4 to 1.7 s | 0.4 to 0.5 s |
| Recoloring Sora, Donald, Goofy and Roxas | 21 to 26 s | about 3 s |

I measured these on one Linux PC against the original's 3.4.0 beta code, so treat them as approximate.

### Randomized puzzle pieces

The 144 puzzle pieces can become items, and the places you find them become locations. Turn it on in
**Locations > Bosses & Misc**.

![The Randomize Puzzle Pieces option](docs/readme/puzzle.png)

### Known issues

- The new UI hasn't been tested on a real Steam Deck, a touchscreen, a PlayStation controller or Windows yet,
  so some things may not work there.
- The in-game seed hash usually doesn't show when the game files are read with Keyhole.
- Dream Drop Distance music, and game installs without an `Image/dt` folder, still need an OpenKH extraction.
- Extracting or importing keyblades still needs the OpenKH tools.
- Seeds can use files from `cache/originals` in the app data folder, so don't delete it while you're using one.

See the [changelog](docs/changelog/index.md) for everything else.

## Running on Linux

The seed generator runs natively on Linux, either from source or as an AppImage.

### From source

Requires Python 3.12 or newer.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python localUI.py
```

Runtime notes:

- Some distributions need Qt's xcb runtime libraries for PySide6 (for example,
  `libxcb-cursor0` on Debian/Ubuntu).
- Extracting and importing keyblades runs the OpenKH Windows executables through
  [Wine](https://www.winehq.org/), so `wine` must be installed for that, and for any `.exe` you add
  under **Cosmetics > Other**. Everything else works without it.
- Cosmetics that use the game's own files read them with [Keyhole](https://github.com/Zexyen/Keyhole),
  which releases include. From source, put the `keyhole` command in the repo root or on
  your `PATH`: `cargo install --locked --git https://github.com/Zexyen/Keyhole --tag v0.1.1 keyhole`
- `extracted_data.zip` (bundled with releases) is needed in the repo root for the
  first-launch data extraction, the same as when building the Windows executable.
- Mutable application data (configuration, presets, autosaves, overrides, and extracted
  data) is stored under `$XDG_DATA_HOME/kh2randomizer`, or
  `~/.local/share/kh2randomizer` when `XDG_DATA_HOME` is not set.

### AppImage

Download `KH2.Randomizer-x86_64.AppImage` from a release (when available), mark it
executable (`chmod +x`), and run it. The in-app updater downloads new AppImage
releases and replaces itself in place. `--updater` opens the updater directly.

To build the AppImage yourself: `packaging/linux/build_appimage.sh` (see the
comments at the top of the script for prerequisites).

## Acknowledgements

Thanks to tommadness, zaktherobot, Kareking and everyone else who worked on the
[original KH2Randomizer](https://github.com/tommadness/KH2Randomizer), which this is built on.

Icons and font by Televo

Special thanks to Sonicshadowsilver2 for the creation of the Garden of Assemblage mod, 1234567890num for helping bring
it to PC, and Bizkit047, Valaxor, and Desa3579 for the original Randomizer

Special thanks to Xeeynamo and the OpenKH team for their reverse engineering effort and the OpenKH Mods Manager, both of
which makes this all possible.
