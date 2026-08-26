# LabiiaLex 1.10.1 Normalization Fixes Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Start LabiiaLex 1.10.1 with reliable normalization navigation, single-click Sim/Nao selection, readable selected rows, and per-variant removal.

**Architecture:** Keep the normalization submenu mounted while modal dialogs run, so returning needs no dialog-specific callback. Keep UI event routing in `FuzzyNormalizerDialog`, but isolate variant-list mutation and selection-style data in small testable helpers; the popup only collects user choices and delegates state changes to those helpers.

**Tech Stack:** Python 3, CustomTkinter, tkinter/ttk, pytest, Git worktrees.

---

### Task 1: Initialize version 1.10.1

**Files:**
- Modify: `tests/test_versioning.py`
- Modify: `VERSION`
- Modify: `src/core/version.py:12`
- Modify: `README.md:3-11`

**Step 1: Write the failing version contract**

Extend `tests/test_versioning.py` so it imports `FALLBACK_VERSION` and asserts:

```python
def test_release_line_is_1_10_1():
    assert APP_VERSION == "1.10.1"
    assert FALLBACK_VERSION == APP_VERSION


def test_readme_announces_1_10_1():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "version-1.10.1-blue" in readme
    assert "## Novidades da 1.10.1" in readme
```

**Step 2: Run the test to verify RED**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_versioning.py`

Expected: FAIL because `APP_VERSION`, the fallback and README still report 1.10.0.

**Step 3: Implement the minimal version changes**

- Set `VERSION` to `1.10.1`.
- Set `FALLBACK_VERSION = "1.10.1"`.
- Change the README badge to 1.10.1.
- Add `## Novidades da 1.10.1` above the existing 1.10.0 section with bullets for the normalization fixes; preserve the 1.10.0 release notes as history.

**Step 4: Run the test to verify GREEN**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_versioning.py`

Expected: all version tests PASS.

**Step 5: Commit**

```powershell
git add -- VERSION src/core/version.py README.md tests/test_versioning.py
git commit -m "chore: start LabiiaLex 1.10.1"
```

### Task 2: Preserve the Normalizar submenu after choosing an option

**Files:**
- Modify: `tests/test_ui_v2_flags.py`
- Modify: `src/ui/widgets/analysis_ribbon.py:586-589`

**Step 1: Write the failing ribbon regression**

Extend `test_analysis_ribbon_normalize_reveals_second_level_options` after invoking `prepare`:

```python
assert calls == ["prepare"]
assert view._normalize_visible is True
assert view._actions_row.winfo_manager() == "pack"
assert view._normalize_frame.winfo_manager() == "pack"
```

Also invoke the `forms` option in a second test and assert the same persistent state.

**Step 2: Run the tests to verify RED**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_ui_v2_flags.py -k normalize`

Expected: FAIL because `_run_normalize_option` currently calls `_hide_normalize_options()`.

**Step 3: Implement the minimal fix**

Change the dispatcher to leave the submenu mounted:

```python
def _run_normalize_option(self, handler: Optional[Callable[[], None]]) -> None:
    if callable(handler):
        handler()
```

**Step 4: Run the tests to verify GREEN**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_ui_v2_flags.py -k normalize`

Expected: both normalization ribbon tests PASS.

**Step 5: Commit**

```powershell
git add -- src/ui/widgets/analysis_ribbon.py tests/test_ui_v2_flags.py
git commit -m "fix: preserve normalization choices after dialog"
```

### Task 3: Make Sim/Nao toggle once per click and retain contrast

**Files:**
- Create: `tests/test_fuzzy_normalizer_dialog_ui.py`
- Modify: `src/ui/dialogs/fuzzy_normalizer_dialog.py:215-255,449-480`

**Step 1: Write failing unit contracts**

Use a fake Treeview and an event object to exercise the real dialog method without creating a window:

```python
def test_selection_cell_click_toggles_once_and_consumes_event():
    dialog = FuzzyNormalizerDialog.__new__(FuzzyNormalizerDialog)
    dialog._tree = FakeTree(region="cell", column="#1", row="0")
    dialog._selected_rows = {"0": True}

    result = dialog._on_tree_click(Event(x=5, y=5))

    assert result == "break"
    assert dialog._selected_rows["0"] is False
    assert dialog._tree.values[0] == "Nao"


def test_selection_style_maps_define_contrasting_foreground():
    colors = {"selection": "#D7E8FF", "text": "#10213A"}
    style_map = FuzzyNormalizerDialog._selection_style_map(colors)
    assert style_map["background"] == [("selected", "#D7E8FF")]
    assert style_map["foreground"] == [("selected", "#10213A")]
```

Use the product string `"Não"` in the actual assertion; the ASCII form above only documents intent in a PowerShell-safe plan.

**Step 2: Run the tests to verify RED**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_fuzzy_normalizer_dialog_ui.py -k "selection_cell or selection_style"`

Expected: FAIL because the click handler returns `None` and no foreground style helper exists.

**Step 3: Implement the minimal event and style changes**

- Bind `_tree` to `<Button-1>` instead of `<ButtonRelease-1>`.
- Return `"break"` only after a valid first-column row toggle.
- Add:

```python
@staticmethod
def _selection_style_map(colors):
    return {
        "background": [("selected", colors["selection"])],
        "foreground": [("selected", colors["text"])],
    }
```

- Pass both lists to `style.map`.
- Configure both `background` and `foreground` for the `checked` and `unchecked` tags.

**Step 4: Run the tests to verify GREEN**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_fuzzy_normalizer_dialog_ui.py -k "selection_cell or selection_style"`

Expected: PASS.

**Step 5: Commit**

```powershell
git add -- src/ui/dialogs/fuzzy_normalizer_dialog.py tests/test_fuzzy_normalizer_dialog_ui.py
git commit -m "fix: make normalization selection reliable and readable"
```

### Task 4: Remove individual variants through a double-click popup

**Files:**
- Modify: `tests/test_fuzzy_normalizer_dialog_ui.py`
- Modify: `src/ui/dialogs/fuzzy_normalizer_dialog.py:467-506`

**Step 1: Write failing routing and mutation tests**

Add tests covering double-click routing, preservation of the canonical form, table refresh and automatic deselection:

```python
def test_double_click_variants_routes_to_variant_editor():
    dialog = FuzzyNormalizerDialog.__new__(FuzzyNormalizerDialog)
    dialog._tree = FakeTree(region="cell", column="#3", row="0")
    calls = []
    dialog._edit_variants = calls.append

    result = dialog._on_tree_double_click(Event(x=50, y=5))

    assert result == "break"
    assert calls == ["0"]


def test_apply_variant_selection_keeps_canonical_and_updates_table():
    dialog = make_dialog_with_cluster("publico", ["publico", "publicos", "publica"])
    dialog._apply_variant_selection("0", ["publica"])
    assert dialog._cluster_objects[0].variants == ["publico", "publica"]
    assert dialog._tree.values[2] == "publica"
    assert dialog._selected_rows["0"] is True


def test_removing_every_variant_deselects_cluster():
    dialog = make_dialog_with_cluster("publico", ["publico", "publicos"])
    dialog._apply_variant_selection("0", [])
    assert dialog._cluster_objects[0].variants == ["publico"]
    assert dialog._tree.values[0] == "Nao"
```

Again use `"Não"` in executable test code.

**Step 2: Run the tests to verify RED**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_fuzzy_normalizer_dialog_ui.py -k "variant"`

Expected: FAIL because column `#3` is ignored and the editor/mutation methods do not exist.

**Step 3: Implement mutation and routing**

- Route `#2` to `_edit_canonical` and `#3` to `_edit_variants`, returning `"break"` when handled.
- Implement `_apply_variant_selection(iid, kept_variants)` to deduplicate choices, exclude the canonical from removable choices, set `cluster.variants = [canonical, *kept]`, refresh column `#3`, and deselect when `kept` is empty.
- Implement `_edit_variants(iid)` as a modal `CTkToplevel` with:
  - a locked canonical label;
  - one checked `CTkCheckBox` per noncanonical variant;
  - `Salvar` and `Cancelar` buttons;
  - `Salvar` delegating all state mutation to `_apply_variant_selection`;
  - window-close behavior equivalent to cancel.

**Step 4: Run the tests to verify GREEN**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_fuzzy_normalizer_dialog_ui.py`

Expected: all dialog UI logic tests PASS.

**Step 5: Run importer regression tests**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests/test_fuzzy_normalizer_metadata.py tests/test_importers.py -k "fuzzy or normal"`

Expected: PASS; removing a variant changes only the replacement map created by `apply_clusters`.

**Step 6: Commit**

```powershell
git add -- src/ui/dialogs/fuzzy_normalizer_dialog.py tests/test_fuzzy_normalizer_dialog_ui.py
git commit -m "feat: allow removing individual normalization variants"
```

### Task 5: Validate the complete 1.10.1 change set

**Files:**
- Modify only if validation exposes a regression.

**Step 1: Run focused tests**

```powershell
$env:PYTHONPATH=(Get-Location).Path
py -3 -m pytest -q tests/test_versioning.py tests/test_ui_v2_flags.py tests/test_fuzzy_normalizer_dialog_ui.py tests/test_fuzzy_normalizer_metadata.py
```

Expected: PASS with no failures.

**Step 2: Compile entry points**

Run: `py -3 -m py_compile main.py src\ui\main_window.py src\ui\widgets\analysis_ribbon.py src\ui\dialogs\fuzzy_normalizer_dialog.py`

Expected: exit code 0.

**Step 3: Run the application self-test**

Run: `py -3 main.py --self-test --json-out tmp_self_test_1_10_1.json`

Expected: exit code 0 and a valid JSON result. Remove only this explicitly named temporary artifact after inspection.

**Step 4: Run the full suite**

Run: `$env:PYTHONPATH=(Get-Location).Path; py -3 -m pytest -q tests`

Expected: at least the baseline `740 passed, 4 skipped`; no failures.

**Step 5: Perform visual QA**

Open a deterministic sample corpus in `FuzzyNormalizerDialog` and verify:

- a single press over Sim/Nao changes it once;
- selected text remains readable in light and dark appearance modes;
- double-clicking `Variantes encontradas` opens the checklist popup;
- saving removes only unchecked variants;
- canceling leaves variants unchanged;
- closing the normalizer returns to the two Normalizar options.

Capture screenshots for evidence when the desktop renderer is available.

**Step 6: Run repository guards**

```powershell
rg -n "retired_analyses|RETIRED_ANALYSIS_TYPES|ground_truth_iramuteq|compare_iramuteq|analisador_rede_textual|Desktop\\analisador\\lexianalyst" .
git lfs ls-files
git diff --check main...HEAD
git status --short
```

Expected: no forbidden active references, LFS assets listed, no whitespace errors, and only intentionally retained validation artifacts.

**Step 7: Commit any validation-only adjustments**

If and only if validation required code changes, repeat the relevant RED/GREEN cycle and commit those files with a narrowly scoped message.
