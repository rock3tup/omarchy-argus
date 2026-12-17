from tools.fork_sync_classify import Change, _added_lines, classify, format_markdown


def ch(path, status="M", old_path=None):
    return Change(status=status, path=path, old_path=old_path)


def test_root_markdown_and_screenshot_images_are_safe():
    changes = [
        ch("README.md"),
        ch("CHANGELOG.md"),
        ch("FORK.md"),
        ch("screenshots/bar.png"),
        ch("screenshots/banner.svg"),
        ch("screenshots/nested/tab-cpu.jpg"),
    ]
    result = classify(changes, [])
    assert result.verdict == "safe"
    assert result.reasons == []


def test_plugin_code_and_config_need_review():
    paths = [
        "BarWidget.qml", "Monitor.qml", "Service.qml", "Model.js",
        "sample.sh", "manifest.json", "qmldir", "preview.png", "LICENSE",
    ]
    for path in paths:
        result = classify([ch(path)], [])
        assert result.verdict == "review", path
        assert result.reasons, path


def test_tests_workflows_and_non_root_markdown_need_review():
    paths = [
        "tests/model.test.js",
        "tests/fixtures/apple-m1-asahi.txt",
        "tests/test_fork_sync.py",
        "tests/README.md",
        ".github/workflows/test.yml",
        ".github/workflows/upstream-sync.yml",
        "tools/fork_sync_classify.py",
        "docs/README.md",
        "subdir/CHANGELOG.md",
    ]
    for path in paths:
        result = classify([ch(path)], [])
        assert result.verdict == "review", path
        assert result.reasons, path


def test_non_image_file_under_screenshots_needs_review():
    for path in ["screenshots/evil.sh", "screenshots/run.qml", "screenshots/dir/x.js"]:
        result = classify([ch(path)], [])
        assert result.verdict == "review", path
        assert result.reasons, path


def test_rename_from_safe_to_code_needs_review():
    result = classify([ch("BarWidget.qml", "R100", old_path="README.md")], [])
    assert result.verdict == "review"
    assert any("BarWidget.qml" in r for r in result.reasons)


def test_rename_from_safe_image_to_script_needs_review():
    result = classify([ch("screenshots/evil.sh", "R100", old_path="screenshots/bar.png")], [])
    assert result.verdict == "review"
    assert any("screenshots/evil.sh" in r for r in result.reasons)


def test_rename_from_code_to_safe_needs_review():
    result = classify([ch("README.md", "R100", old_path="sample.sh")], [])
    assert result.verdict == "review"
    assert any("sample.sh" in r for r in result.reasons)


def test_rename_between_safe_paths_is_safe():
    result = classify([ch("FORK.md", "R100", old_path="README.md")], [])
    assert result.verdict == "safe"


def test_risk_findings_are_reported_even_for_safe_paths():
    result = classify([ch("README.md")],
                      [("README.md", "see https://evil.example/path")])
    assert result.verdict == "safe"
    assert any(f["kind"] == "risk" and "url" in f["reason"] for f in result.findings)


def test_risk_scanner_flags_network_process_eval_input_privilege_encoding():
    lines = [
        ("Model.js", "const cp = require('child_process')"),
        ("Model.js", "x = eval('1+1')"),
        ("sample.sh", "cat /dev/input/event0"),
        ("Model.js", "fetch('https://example.invalid/x')"),
        ("sample.sh", "sudo chmod +x sample.sh"),
        ("Model.js", "atob('Zm9v')"),
        ("sample.sh", "rm -rf /tmp/x"),
    ]
    result = classify([ch("Model.js"), ch("sample.sh")], lines)
    assert result.verdict == "review"
    reasons = {f["reason"] for f in result.findings}
    assert {"process", "dynamic_code", "input_access", "network",
            "privilege", "encoding", "destructive"} <= reasons


def test_markdown_contains_verdict_and_findings():
    result = classify([ch("Model.js")],
                      [("Model.js", "eval('x')")])
    text = format_markdown(result)
    assert "review" in text
    assert "Model.js" in text
    assert "dynamic_code" in text


def test_added_lines_starting_with_double_plus_are_kept():
    diff = (
        "diff --git a/x b/x\n"
        "--- a/x\n"
        "+++ b/x\n"
        "@@ -0,0 +1,2 @@\n"
        "+++ foo\n"
        "+bar\n"
    )
    assert _added_lines(diff) == [("x", "++ foo"), ("x", "bar")]


def test_removed_line_starting_with_double_minus_is_not_a_header():
    diff = (
        "diff --git a/x b/x\n"
        "--- a/x\n"
        "+++ b/x\n"
        "@@ -1,2 +1,1 @@\n"
        "--- removed\n"
        "+added\n"
    )
    assert _added_lines(diff) == [("x", "added")]
