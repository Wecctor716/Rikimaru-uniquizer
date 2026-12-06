# Rikimaru desktop design

Python + CustomTkinter; all media work stays in `core/` and off the Tk event loop.
Primary task: choose a video/archive, choose output, run, open the result.

- Matte studio / Swiss minimalism, warm off-white workspace, white panels, cobalt accent.
  Direction informed by UI UX Pro Max (nextlevelbuilder/ui-ux-pro-max-skill).
  No gradients, glow,
  raster backgrounds, decorative illustrations, animation loops, or nested cards.
- Palette is defined in `utils/constants.py`; reusable controls in `ui/components.py`.
- Type: Helvetica Neue on macOS, Segoe UI elsewhere; 28 px page title, 15 px section
  title, 13 px controls, 12 px secondary text. Menlo/Consolas for the log.
- Spacing: 4 px base, 16 px between sections, 20 px section inset, 28 px workspace inset.
- Corners: 10 px buttons, 16 px sections. Border-based separation, no shadows.
- Persistent 224 px navigation; one page visible at a time; permanent run/progress bar.
- Segmented processing modes and right-aligned switches for optional sections.
- Supported minimum: 860×640 logical pixels. Fields reflow; pages scroll vertically.
- First page: mutually exclusive single video / copies / ZIP modes. Show only relevant outputs.
- Optional features own their disabled controls. Keep labels visible. Timing preservation
  explicitly disables trimming. Running jobs lock settings; navigation and log remain available.
- Success, cancellation and failure are distinct. Routine feedback is inline. Confirmation
  dialogs are reserved for replacing files and closing a running job.
- Primary commands support keyboard activation and visible focus; focus scrolls into view.
- Create pages lazily, retain them, use native canvas scrolling without layout flushes.
  Coalesce progress, bound logs, inspect source media in workers. Never call Tk from a worker.
- Recheck startup, first/repeat navigation, resize, errors and cancellation after UI changes.
  Screenshots and manual accessibility scope are in `docs/ux/README.md`.
