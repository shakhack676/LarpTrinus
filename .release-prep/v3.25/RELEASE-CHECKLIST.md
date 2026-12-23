# Local release preparation

- Target repository: https://github.com/shakhack676/LarpTrinus
- Proposed tag: v3.25. Create as a draft only.
- README is ready for review. Do not stage unrelated local files.
- The local AppImage checksum is recorded in SHA256SUMS. Verify from the project root with `sha256sum -c .release-prep/v3.25/SHA256SUMS`.
- Do not attach the AppImage yet. Its runtime bundles GNU readline and gdbm libraries, which are GPL-3.0-or-later in the host packages used for packaging. The inspected AppDir did not contain their corresponding license/source materials. Verify the exact bundled components, notices, corresponding source and distribution method before release.
- Windows workflow exists on main. No public run was visible during review. Run it with an authorized account, inspect its tests and notices, and attach a verified package only to the draft after license review.
- GitHub authentication is required to inspect existing drafts and create or update the draft. Preserve any existing draft and never publish it automatically.
