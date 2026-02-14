"Define Python linter aspects"

load("@aspect_rules_lint//lint:ty.bzl", "lint_ty_aspect")

ty = lint_ty_aspect(
    # binary = "@multitool//tools/ty",
    binary = "@aspect_rules_lint//lint:ty_bin",
    config = Label("//tools/ty-configs:ty.toml"),
    rule_kinds = ["py_binary", "py_library", "py_test"],
)
