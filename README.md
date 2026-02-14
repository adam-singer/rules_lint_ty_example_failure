# Bazel `run_shell` Parameter Passing Bug Demonstration

This project demonstrates a bug in Bazel's `run_shell` action when shell commands exceed a certain length threshold.

## The Bug

When using `aspect_rules_lint` with many pip dependencies (322 in this case), the generated shell command becomes so long that Bazel's `run_shell` writes it to a `.sh` file instead of inlining it. However, the way `run_shell` passes arguments to this generated script causes a parameter ordering bug.

### Failing Case: `//src/mylib:http_utils` (322 dependencies)

```bash
bazel build --config=lint //src/mylib:http_utils
```

**What happens:**
1. With 322 pip dependencies, there are 322 `--extra-search-path` flags to pass to `ty`
2. The shell command becomes too long, so Bazel writes it to `http_utils.run_shell_0.sh`
3. Bazel invokes it as:
   ```bash
   /bin/bash -c bazel-out/k8-fastbuild/bin/src/mylib/http_utils.run_shell_0.sh '' check --force-exclude src/mylib/http_utils.py --color always --config-file tools/ty-configs/ty.toml
   ```
4. The generated script receives `''` as `$1`, `check` as `$2`, etc., but doesn't handle these parameters correctly
5. The `--extra-search-path` flags end up being passed to `ty` as the first argument, before the `check` subcommand
6. **Result:** `error: unexpected argument '--extra-search-path' found`

**The command that gets executed (wrong):**
```bash
ty --extra-search-path external/rules_python++pip+pip_39_requests/site-packages ... check --force-exclude ...
#  ^^^^^^^^^^^^^^^^^^^^^ This should come AFTER 'check', not before!
```

### Working Case: `//src/mylib:http_utils_lint_fail` (2 dependencies)

```bash
bazel build --config=lint //src/mylib:http_utils_lint_fail
```

**What happens:**
1. With only 2 pip dependencies (`requests` and `pydantic`), there are only a few `--extra-search-path` flags
2. The shell command is short enough to be inlined directly in the `bash -c` invocation
3. No external `.sh` file is created
4. The command is executed inline with proper parameter positioning:
   ```bash
   bash -c 'EXTRA_SEARCH_PATHS=...
   bazel-out/.../ty $@ $EXTRA_SEARCH_PATHS ...' '' check --force-exclude ...
   ```
5. Parameters are correctly positioned: `ty check ... --extra-search-path ...`
6. ✅ **Result:** `All checks passed!`

**The command that gets executed (correct):**
```bash
ty check --force-exclude src/mylib/http_utils_lint_fail.py ... --extra-search-path external/rules_python++pip+pip_39_requests/site-packages ...
#  ^^^^^ Subcommand comes first, flags come after!
```

## The Fix

Uncommenting this git_override in `MODULE.bazel`:

```python
git_override(
    module_name = "aspect_rules_lint",
    remote = "https://github.com/bazeltools/rules_lint.git",
    # https://github.com/aspect-build/rules_lint/pull/758
    commit = "4c52c8be33fdda8069ed282f54b0afaaf70a043c",
)
```

**Why this fixes it:**

PR #758 changes how the shell script is generated. Instead of relying on `run_shell` to pass arguments as positional parameters to the script, it embeds the full command directly into the generated `.sh` file with proper parameter expansion. This ensures that the command structure is preserved:

```bash
# Fixed script structure
bazel-out/.../ty $@ $EXTRA_SEARCH_PATHS
#               ^^  ^^^^^^^^^^^^^^^^^^
#               |   These flags come AFTER the subcommand ($@)
#               Subcommand and its flags (check --force-exclude ...)
```

The fix writes the environment setup and command invocation directly into the `.sh` file, so the script doesn't need to rely on external positional parameters being passed in the correct order.

## Why This Wasn't Caught in `aspect_rules_lint` Tests

The bug wasn't observed in the aspect_rules_lint test suite because:
- Test targets typically have few dependencies (< 10)
- With few dependencies, there are few `--extra-search-path` flags
- The shell command stays under the length threshold (~32KB)
- Bazel inlines the command instead of writing it to a `.sh` file
- The bug only manifests when the command exceeds the threshold and triggers `.sh` file generation

This project specifically includes **322 pip dependencies** in `//src/mylib:http_utils` to force the shell command over the threshold and trigger the bug.

## Project Structure

- `src/mylib/http_utils.py` - Library with 322 pip dependencies (triggers bug)
- `src/mylib/http_utils_lint_fail.py` - Library with 2 pip dependencies (works correctly)
- `tools/lint/linters.bzl` - Configures ty linter
- `tools/multitool.lock.json` - Pins ty binary version
- `tools/ty-configs/ty.toml` - Ty linter configuration
- `MODULE.bazel` - Contains the git_override fix (currently commented out)

## Reproducing the Bug

### Step 1: Verify the bug exists (without fix)

Ensure the git_override is commented out in `MODULE.bazel`:

```python
# git_override(
#     module_name = "aspect_rules_lint",
#     ...
# )
```

Run the failing build:
```bash
bazel build --config=lint //src/mylib:http_utils
```

**Expected output:**
```
error: unexpected argument '--extra-search-path' found

Usage: ty <COMMAND>

For more information, try '--help'.
```

### Step 2: Verify the workaround (fewer dependencies)

Run the working build with fewer dependencies:
```bash
bazel build --config=lint //src/mylib:http_utils_lint_fail
```

**Expected output:**
```
All checks passed!
INFO: Build completed successfully
```

### Step 3: Apply the fix

Uncomment the git_override in `MODULE.bazel`:

```python
git_override(
    module_name = "aspect_rules_lint",
    remote = "https://github.com/bazeltools/rules_lint.git",
    # https://github.com/aspect-build/rules_lint/pull/758
    commit = "4c52c8be33fdda8069ed282f54b0afaaf70a043c",
)
```

Run the previously failing build:
```bash
bazel build --config=lint //src/mylib:http_utils
```

**Expected output:**
```
All checks passed!
INFO: Build completed successfully
```

✅ Build succeeds with all 322 dependencies!

## Technical Details

The bug occurs because `run_shell` generates a script file when the command length exceeds Bazel's internal threshold. When this happens:

**Buggy behavior (without fix):**
```bash
# Step 1: Bazel writes incomplete script to http_utils.run_shell_0.sh
# The script expects to use $@ and other positional parameters

# Step 2: Bazel invokes:
bash -c http_utils.run_shell_0.sh '' check --force-exclude src/mylib/http_utils.py ...

# Step 3: Inside the script, parameter expansion happens incorrectly
# $EXTRA_SEARCH_PATHS gets expanded before $@ (the check subcommand)
# Result: ty --extra-search-path ... check ...  (WRONG ORDER)
```

**Fixed behavior (with PR #758):**
```bash
# Step 1: Bazel writes complete script to .sh file
# The script has the full command embedded with proper variable ordering:
#   ty $@ $EXTRA_SEARCH_PATHS

# Step 2: Bazel invokes the script with arguments
# Step 3: Inside the script:
#   $@ expands to: check --force-exclude src/mylib/http_utils.py ...
#   $EXTRA_SEARCH_PATHS expands to: --extra-search-path ... --extra-search-path ...
# Result: ty check --force-exclude ... --extra-search-path ... (CORRECT ORDER)
```

## Summary

This project demonstrates a subtle bug in how Bazel's `run_shell` handles long shell commands that exceed its internal threshold. The bug causes command-line arguments to be passed in the wrong order when the command is written to an external `.sh` file, breaking tools that expect subcommands before flags (like `ty check --extra-search-path ...`).

The fix in PR #758 resolves this by embedding the complete command structure directly in the generated script, ensuring correct parameter ordering regardless of command length.
