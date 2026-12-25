# Project
Al-Habeeb Engineering & Contracting — structural design and checking of concrete elements to ECP 203-2020 (ACI 318-19 for post-tensioned slabs only), as a Python library with a CLI and an HTTP API.
Main user: Eng. Ahmed Aref. Anything a client or a consultant reads is in Arabic.

All code lives in `Egyptian codes/`. That folder has its own `CLAUDE.md` with the engineering rules; read it before touching the library.

# Commands
Run all of these from inside `Egyptian codes/`.
- Install: `pip install -r requirements-dev.txt`
- Run (API): `uvicorn api.main:app --host 0.0.0.0 --port 8000`
- Run (one element from the CLI): `python3 -m ecp203 examples/beam.json -o reports/beam.md`
- Check (must pass before you say done): `python3 -m pytest -q tests`
- Run one file only: `python3 -m pytest -q tests/test_api.py`

# Never
- Never change or delete anything under /issued or /archive. Those are signed, issued documents.
- Never put a real client name, price, contract number or phone number into sample data, tests or screenshots.
- Never overwrite a source file. Write the new version next to it.
- Never send, email or upload anything. Produce the file and stop.
- Never invent a quantity, a unit price, a code or a standard number. Write TODO and list it at the end.

# How we work
- BOQ lines keep their item number, unit, quantity and unit price. Never merge, round or drop a line.
- Every sheet has a header row and a total row. Check the total against the lines before you change anything.
- Client-facing output goes on the official letterhead and is signed:
  مهندس / أحمد محمد عارف
  مدير فني لشركة الحبيب للهندسة والمقاولات
- Interface text is Arabic, right to left. Item codes, units and Latin names stay as they are.

# Done means
- The check command passes, and you show me the command and its output.
- One short list at the end: every file you changed, and anything you could not do.

# Gotchas
- The code folder is named `Egyptian codes` with a space: always quote the path, or `cd` into it first.
- A code coefficient goes in `ecp203/params.py` only (ACI ones at the top of `aci318/pt_slab.py`), with a `Ref`. Anything marked `verified=False` came from OCR or the 2007 edition and is not confirmed against the original.
