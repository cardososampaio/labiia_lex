from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_frozen_self_test_requires_lock_not_bundled_r():
    import main

    required = main._required_resource_relatives(frozen=True)

    assert "installer/manifests/r_environment_lock.json" in required
    assert "resources/R/bin/Rscript.exe" not in required


def test_shipped_config_starts_imports_in_portuguese():
    config = json.loads((PROJECT_ROOT / "config.json").read_text(encoding="utf-8"))

    assert config["corpus_language"] == "pt"


def test_self_test_requires_all_multilingual_dictionary_resources():
    import main

    required = set(main._required_resource_relatives(frozen=True))

    assert {
        f"dictionaries/{kind}_{language}.txt"
        for kind in ("lexique", "expression")
        for language in ("pt", "en", "sp")
    }.issubset(required)


def test_self_test_requires_the_complete_help_site():
    import main

    required = set(main._required_resource_relatives(frozen=True))

    assert {
        "docs/help/analises.html",
        "docs/help/faq.html",
        "docs/help/geral.html",
        "docs/help/glossario.html",
        "docs/help/limpeza.html",
        "docs/help/matriz.html",
        "docs/help/sobre.html",
        "docs/help/styles.css",
    }.issubset(required)


def test_r_core_manifest_matches_required_packages():
    from src.visualization.r_integration.r_bridge import REQUIRED_PACKAGES
    from src.analysis.similitude.visualization import _STRICT_R_PACKAGES

    manifest_path = PROJECT_ROOT / "installer" / "manifests" / "r_packages_core.json"
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_packages = set(manifest_payload["packages"])

    assert manifest_packages == set(REQUIRED_PACKAGES)
    assert {"topicmodels", "slam", "rgexf", "ldatuning", "fmsb"}.issubset(manifest_packages)
    assert set(_STRICT_R_PACKAGES).issubset(manifest_packages)


def test_r_optional_manifest_contains_only_base_runtime_helpers():
    from src.visualization.r_integration.r_bridge import OPTIONAL_PACKAGES

    manifest_path = PROJECT_ROOT / "installer" / "manifests" / "r_packages_optional.json"
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_packages = set(manifest_payload["packages"])

    assert manifest_packages == set(OPTIONAL_PACKAGES)
    assert manifest_packages == {"tcltk"}


def test_r_lock_manifest_matches_external_r_strategy_and_lda_packages():
    from src.analysis.similitude.visualization import _STRICT_R_PACKAGES

    lock_path = PROJECT_ROOT / "installer" / "manifests" / "r_environment_lock.json"
    lock_payload = json.loads(lock_path.read_text(encoding="utf-8"))
    lock_packages = set(lock_payload["packages"])

    assert lock_payload["require_bundled_runtime"] is False
    assert lock_payload["external_runtime_required"] is True
    assert lock_payload["versioned_library"] is True
    assert lock_payload["r_version_min"] == "4.5.0"
    assert lock_payload["mirror_policy"]["r_4_6_plus_primary"] == "https://cloud.r-project.org"
    assert {"topicmodels", "slam", "rgexf", "ldatuning", "fmsb"}.issubset(lock_packages)
    assert set(_STRICT_R_PACKAGES).issubset(lock_packages)
    assert lock_payload["archive_sources"]["rgexf"].endswith("rgexf_0.16.2.tar.gz")
    assert lock_payload["archive_sources"]["ldatuning"].endswith("ldatuning_1.0.2.tar.gz")


def test_build_script_does_not_require_bundled_r_runtime():
    build_script = (PROJECT_ROOT / "scripts" / "build_release_installer.ps1").read_text(
        encoding="utf-8"
    )

    assert "BundledRRuntimeDir" not in build_script
    assert "AllowNoBundledR" not in build_script
    assert "resources\\R\\bin\\Rscript.exe" not in build_script
    assert "install_python_packages.py" not in build_script
    assert "validate_install.ps1" in build_script
    assert "lda_topicmodels.R" in build_script
    assert "topicmodels" in build_script
    assert "slam" in build_script
    assert "not_configured" in build_script
    assert "function Get-TrimmedEnvValue" in build_script
    assert "function Test-IsWindowsAppAlias" in build_script
    assert "Microsoft\\WindowsApps" in build_script
    assert "Get-TrimmedEnvValue \"LEXI_SIGN_PFX_PATH\"" in build_script
    assert "ForEach-Object { $_.Trim() }" not in build_script
    assert "labiia_lex-Setup-x64-" in build_script
    assert "git status --porcelain --untracked-files=no" in build_script
    assert "Sort-Object LastWriteTime" not in build_script


def test_verify_script_validates_staged_installer_runtime_by_default():
    verify_script = (
        PROJECT_ROOT / "scripts" / "verify_release_installer.ps1"
    ).read_text(encoding="utf-8")

    assert "[switch]$FullRuntimeCheck" in verify_script
    assert '$selfTestProfile = if ($FullRuntimeCheck) { "full" } else { "installer_quick" }' in verify_script
    assert '$stageExe = Join-Path $stageDir "LabiiaLex.exe"' in verify_script
    assert "Start-Process -FilePath $stageExe" in verify_script
    assert "--exe $stageExe" in verify_script
    assert "Resolve-PythonForVerification" in verify_script
    assert "labiia_lex-Setup-x64-{0}.exe" in verify_script
    assert "Sort-Object LastWriteTime" not in verify_script


def test_verify_script_allows_full_runtime_checks_to_finish():
    verify_script = (
        PROJECT_ROOT / "scripts" / "verify_release_installer.ps1"
    ).read_text(encoding="utf-8")

    assert '$selfTestTimeoutSeconds = if ($FullRuntimeCheck) { 900 } else { 300 }' in verify_script
    assert ".AddSeconds($selfTestTimeoutSeconds)" in verify_script
    assert "--timeout $selfTestTimeoutSeconds" in verify_script
    assert ".AddMinutes(5)" not in verify_script


def test_e2e_script_uses_the_versioned_setup_path():
    e2e_script = (PROJECT_ROOT / "scripts" / "run_installer_e2e.ps1").read_text(
        encoding="utf-8"
    )

    assert "labiia_lex-Setup-x64-{0}.exe" in e2e_script
    assert "Sort-Object LastWriteTime" not in e2e_script


def test_pyinstaller_spec_does_not_bundle_legacy_textual_network_resource():
    spec_text = (PROJECT_ROOT / "labiialex_app.spec").read_text(encoding="utf-8")

    assert "analisador_rede_textual" not in spec_text


def test_pyinstaller_spec_bundles_semantic_runtime_dependencies():
    spec_text = (PROJECT_ROOT / "labiialex_app.spec").read_text(encoding="utf-8")

    assert "collect_submodules('sklearn.feature_extraction')" in spec_text
    assert "collect_submodules('sklearn.decomposition')" in spec_text
    assert "collect_submodules('yake')" in spec_text
    assert "collect_data_files('yake')" in spec_text
    assert "'cleantext'" in spec_text
    assert "'tkinterweb'" in spec_text
    assert "'sklearn'," not in spec_text


def test_pyinstaller_spec_embeds_current_windows_version_metadata():
    spec_text = (PROJECT_ROOT / "labiialex_app.spec").read_text(encoding="utf-8")
    version_info_path = PROJECT_ROOT / "installer" / "windows_version_info.txt"

    assert "version='installer/windows_version_info.txt'" in spec_text
    assert version_info_path.exists()

    version_info = version_info_path.read_text(encoding="utf-8")
    assert "filevers=(1, 20, 1, 0)" in version_info
    assert "prodvers=(1, 20, 1, 0)" in version_info
    assert "StringStruct('FileVersion', '1.20.1.0')" in version_info
    assert "StringStruct('ProductVersion', '1.20.1')" in version_info
    assert "StringStruct('ProductName', '<labiia_lex>')" in version_info
    assert "StringStruct('OriginalFilename', 'LabiiaLex.exe')" in version_info


def test_python_manifest_includes_semantic_runtime_dependencies():
    manifest_path = PROJECT_ROOT / "installer" / "manifests" / "python_packages_core.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    packages = set(payload["packages"])

    assert "scikit-learn>=1.3.0" in packages
    assert "clean-text>=0.7.1" in packages
    assert "tkinterweb>=3.24.0" in packages
    assert "yake>=0.4.8" in packages


def test_self_test_validates_semantic_dependencies():
    main_text = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")

    assert "semantic_dependencies_ok" in main_text
    assert "sklearn.feature_extraction.text" in main_text
    assert "sklearn.decomposition" in main_text
    assert "yake" in main_text
    assert "KeywordExtractor" in main_text
    assert "r_libs_user" in main_text
    assert "r_packages_built_mismatch" in main_text
    assert "r_text_pipeline_smoke_ok" in main_text


def test_inno_installer_uses_external_r_check_script():
    iss_text = (PROJECT_ROOT / "installer" / "inno" / "LabiiaLex.iss").read_text(
        encoding="utf-8"
    )

    assert "check_r.ps1" in iss_text
    assert "R externo obrigatorio" in iss_text
    assert "MajorMinorVersionToken" in iss_text
    assert "R\\library\\" in iss_text
    assert "FindBundledRScript" not in iss_text
    assert "Reparar pacotes R do labiia_lex" in iss_text
    assert "--repair-r-packages" in iss_text
    assert "DelTree(ExpandConstant('{app}')" not in iss_text


def test_inno_installer_exposes_real_project_identity_and_version_metadata():
    iss_text = (PROJECT_ROOT / "installer" / "inno" / "LabiiaLex.iss").read_text(
        encoding="utf-8"
    )

    assert "AppPublisherURL=https://github.com/cardososampaio/labiia_lex" in iss_text
    assert "AppSupportURL=https://github.com/cardososampaio/labiia_lex/issues" in iss_text
    assert "AppUpdatesURL=https://github.com/cardososampaio/labiia_lex/releases" in iss_text
    assert "labiialex.local" not in iss_text
    assert "VersionInfoCompany=labiia_lab" in iss_text
    assert "VersionInfoDescription=<labiia_lex> Setup" in iss_text
    assert "VersionInfoProductName=<labiia_lex>" in iss_text
    assert "VersionInfoProductVersion={#AppVersion}" in iss_text
    assert "VersionInfoVersion={#AppVersion}" in iss_text

    build_script = (PROJECT_ROOT / "scripts" / "build_release_installer.ps1").read_text(
        encoding="utf-8"
    )
    assert 'https://github.com/cardososampaio/labiia_lex' in build_script
    assert "labiialex.local" not in build_script


def test_installer_documentation_uses_current_setup_name():
    readme = (PROJECT_ROOT / "installer" / "README-Instalador.md").read_text(
        encoding="utf-8"
    )

    assert "labiia_lex-Setup-x64-1.20.1.exe" in readme
    assert "labiia_lex-Setup-x64-1.0.9.exe" not in readme


def test_inno_installer_reports_r_provisioning_failure_as_setup_failure():
    iss_text = (PROJECT_ROOT / "installer" / "inno" / "LabiiaLex.iss").read_text(
        encoding="utf-8"
    )

    assert "GetExceptionMessage" in iss_text
    assert "AddPostInstallWarning" in iss_text
    assert "ShowPostInstallWarnings" in iss_text
    assert "#error AppVersion" in iss_text
    assert "RunRPackageProvisioningWithRetry" in iss_text
    assert "MB_RETRYCANCEL" in iss_text
    assert "WizardSilent" in iss_text
    assert "InstallFailed := True" in iss_text
    assert "function GetCustomSetupExitCode(): Integer;" in iss_text
    assert "Abort;" not in iss_text


def test_inno_installer_requires_cran_before_copying_files():
    iss_text = (PROJECT_ROOT / "installer" / "inno" / "LabiiaLex.iss").read_text(
        encoding="utf-8"
    )

    prepare_to_install = iss_text.split("function PrepareToInstall", 1)[1].split(
        "function RunRPackageProvisioning", 1
    )[0]
    assert "if not RCheckCranReachable then" in prepare_to_install


def test_r_package_installer_cleans_stale_lock_directories():
    installer_text = (
        PROJECT_ROOT / "installer" / "scripts" / "install_r_packages.R"
    ).read_text(encoding="utf-8")

    assert "cleanup_install_artifacts" in installer_text
    assert "00LOCK" in installer_text
    assert "00LOCK-%s" in installer_text
    assert "Final clean retry" in installer_text


def test_r_package_installer_handles_windows_revocation_and_missing_descriptions():
    installer_text = (
        PROJECT_ROOT / "installer" / "scripts" / "install_r_packages.R"
    ).read_text(encoding="utf-8")

    assert 'Sys.setenv(R_LIBCURL_SSL_REVOKE_BEST_EFFORT = "TRUE")' in installer_text
    assert installer_text.count("is.null(desc) || !is.list(desc)") == 2


def test_r_package_installer_load_validates_strict_similitude_packages():
    installer_text = (
        PROJECT_ROOT / "installer" / "scripts" / "install_r_packages.R"
    ).read_text(encoding="utf-8")

    assert "critical_load_pkgs <- unique(core_pkgs)" in installer_text
    assert "archive_source_url <- function(pkg)" in installer_text
    assert "ldatuning_1.0.2.tar.gz" in installer_text
    assert "rgexf_0.16.2.tar.gz" in installer_text


def test_r_installer_uses_versioned_library_and_r46_mirror_policy():
    installer_text = (
        PROJECT_ROOT / "installer" / "scripts" / "install_r_packages.R"
    ).read_text(encoding="utf-8")
    check_r_text = (PROJECT_ROOT / "installer" / "scripts" / "check_r.ps1").read_text(
        encoding="utf-8"
    )

    assert "ensure_versioned_lib_path" in installer_text
    assert "r_version_minor" in installer_text
    assert "package_needs_reinstall_for_r" in installer_text
    assert "run_text_pipeline_smoke" in installer_text
    assert "text_pipeline_smoke" in installer_text
    assert "allow_source_fallback" in installer_text
    assert "r_version_at_least(\"4.6.0\")" in installer_text
    assert '[string]$MinVersion = "4.5.0"' in check_r_text
    assert '"stopwords"' in installer_text
    assert '"stringi"' in installer_text
    assert '"path_priority"' in check_r_text
    assert '{ $_["version_sort_key"] }, { $_["path_priority"] } -Descending' in check_r_text
    assert '"C:\\R"' in check_r_text
    assert '"C:\\tools\\R"' in check_r_text


def test_repair_r_packages_cli_is_exposed_without_opening_main_ui():
    main_text = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")

    assert "--repair-r-packages" in main_text
    assert "r_package_repair_state_" in main_text
    assert "r_repair_state.json" in main_text
    assert "install_r_packages.R" in main_text


def test_help_mentions_current_wordcloud_shapes():
    help_text = (PROJECT_ROOT / "docs" / "help" / "geral.html").read_text(
        encoding="utf-8"
    )

    for shape in (
        "cardioid",
        "diamond",
        "square",
        "triangle-forward",
        "triangle-upright",
        "pentagon",
        "star",
    ):
        assert shape in help_text


# --- Instalador 1.20.1: R automático, WebView2 e build limpo -----------------

def test_r_runtime_manifest_pins_official_installer_with_sha256():
    runtime = json.loads((PROJECT_ROOT / "installer" / "manifests" / "r_runtime.json").read_text(encoding="utf-8"))
    assert runtime["min_r_version"] == "4.5.0"
    assert runtime["file_name"] == f"R-{runtime['version']}-win.exe"
    assert len(runtime["sha256"]) == 64
    assert all(url.startswith("https://") and f"/old/{runtime['version']}/" in url for url in runtime["urls"])
    assert "/CURRENTUSER" in runtime["silent_args"] and "/VERYSILENT" in runtime["silent_args"]
    for name in ("r_packages_core.json", "r_packages_optional.json"):
        manifest = json.loads((PROJECT_ROOT / "installer" / "manifests" / name).read_text(encoding="utf-8"))
        assert manifest["min_r_version"] == "4.5.0"


def test_inno_installs_r_and_webview2_and_drops_embeddings_task():
    iss = (PROJECT_ROOT / "installer" / "inno" / "LabiiaLex.iss").read_text(encoding="utf-8")
    assert "function DownloadAndInstallR(" in iss
    assert "CreateDownloadPage(" in iss and "{#RRuntimeSHA256}" in iss
    assert "procedure EnsureWebView2();" in iss
    assert "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" in iss
    assert r'installer\redist\MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy' in iss
    assert 'Name: "semantic_topics"' not in iss
    assert "VersionTokenAtLeast(Token, '4.0.0')" not in iss


def test_release_build_uses_clean_worktree_and_sanitizes_config():
    build = (PROJECT_ROOT / "scripts" / "build_release_installer.ps1").read_text(encoding="utf-8")
    assert "function Invoke-CleanWorktreeBuild" in build and "worktree add --detach" in build
    assert "function Clear-PersonalConfig" in build
    assert '"last_analysis_params"' in build and '"show_startup_about"' in build
    assert "Assert-FileSha256 -Path $rInstaller" in build
    assert "Microsoft Corporation" in build
    assert (PROJECT_ROOT / "installer" / "LEIA-ME-1.20.1.txt").is_file()
