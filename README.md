# P4 · Silent Execution — Ransomware Incident Simulator

Educational simulation of a ransomware incident. Everything is **fictitious and in-memory** — no real files, browsers, or network are touched.

## Install

Requires Python 3.10+. Tkinter is included with official Python on Windows.

```bash
cd TP
python app.py
```
(If `python` is not recognized: `py -3 app.py`)

## Run

1. Launch `python app.py`.
2. Test the calculator: `12 + 7 =` → `19`.
3. Pick a scenario (A, B, C, or D).
4. Read the prediction aloud, then click **▶ Launch simulation**.
5. Watch files turn red (blocked) then green (restored). Read the timestamped journal.
6. Click **Export journal** to save TXT + JSON in `logs/`.

## Scenarios

- **A** — Complete profile (10 entries, 3 files).
- **B** — Missing category (`cookies` absent → `ABSENTE:0_entree`).
- **C** — Official case `F01`: 2 blocks = 1 file blocked (not 2).
- **D** — Invented file `archive_opale_613.txt`.

## AI declaration

Per project rules, AI assistance (OpenBot) was used to restructure code, add tests, improve the UI, and write documentation. The code was reviewed and run locally.

## Tests

```bash
python -m unittest discover -s tests -v
```
Expected: `Ran 76 tests ... OK`.

## Demo Video

Watch the full demonstration:

[Demo Video on Google Drive](https://drive.google.com/file/d/1lWd9tz6F0SB8ewuw9SIXVkIsVxTQbuol/view?usp=sharing)
