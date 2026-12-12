# Spike: helper risks R-01, R-02, R-05

Status: Throwaway prototype. Do not use this code in the product. Date: 2026-12-12.

This document uses ASD-STE100 Simplified Technical English.

## Purpose

This prototype examines three risks from `docs/requirements.md`, section 5.2:

- R-05: An AppKit bundle executable that starts directly (not through LaunchServices) can show a window with `WKWebView`. It must not take the focus.
- R-02: Mermaid renders under the ADR-010 Content Security Policy (CSP) without `'unsafe-eval'`.
- R-01: `http` images load from a page that a custom URL scheme serves. The `block_remote_images` CSP blocks them.

## How to run

```sh
spike/run.sh
```

- `run.sh` calls `build.sh`, then `python3 -I driver.py`. The exit code is 0 if no check has the status FAIL.
- `build.sh` builds with `DEVELOPER_DIR=/Library/Developer/CommandLineTools`. It does not use Xcode. It makes two ad-hoc signed bundles:
  - `build/AceSpike.app`: `Info.plist` has `NSAllowsArbitraryLoadsInWebContent = true` (ADR-010).
  - `build/AceSpikeNoATS.app`: no ATS key. This is a control case for R-01.
- `fetch-mermaid.sh` downloads `mermaid@12.4.1` from the npm registry and verifies the npm `sha512` integrity value. Node.js is not necessary: the npm tarball contains the prebuilt IIFE file `dist/mermaid.min.js`. The file is not in git.
- The run makes `out/` (not in git). `evidence/` has a copy of the snapshots and `results.json` of the run below.
- The run shows a window for approximately 10 seconds. The last step (positive control) activates the spike window one time.

## Files

| File | Description |
|---|---|
| `Package.swift` | SwiftPM package. Deployment target macOS 26. No XCTest. |
| `Sources/AceSpike/main.swift` | Helper: `--stdio` protocol, window, `WKWebView`, scheme handlers `ace-app:` and `ace-file:`, CSP header, snapshots, state reports. |
| `Info.plist.in` | Template for the two bundles. `LSUIElement = true`. |
| `web/` | Page (`index.html`), renderer stub (`app.js`, `boot.js`), CSS. |
| `driver.py` | Test driver. It acts like the Sublime Text package (ADR-007): `subprocess.Popen` with pipes, JSON lines. |
| `build.sh`, `fetch-mermaid.sh`, `run.sh` | Build and run scripts. |
| `evidence/` | Snapshots (PNG) and `results.json` of the run below. |

## Environment of the run

- macOS 27.2.1 (build 26B8132), Apple Silicon. Swift 6.4.2 from the Command Line Tools.
- Binary: `minos 26.0`, `Signature=adhoc`.
- The screen was locked during the run (`IOConsoleLocked = true`, frontmost process `loginwindow`). See "Limits".
- Network: available. DNS for `localtest.me` (resolves to `127.0.0.1`): available.

## Results

| Risk | Check | Status | Evidence |
|---|---|---|---|
| R-05 | Start without LaunchServices | PASS | `ready` in 372 ms. `Bundle.main` is the `.app` bundle. Bundle ID is correct. Activation policy is `accessory`. |
| R-05 | `WKWebView` renders, JS round trip | PASS | Native to JS (`callAsyncJavaScript`) returns a result. JS to native (`postMessage`) arrives. `r05-render.png`. |
| R-05 | Window appears | PASS | Before `show`: not visible, 0 on-screen windows. After `show`: visible, 1 on-screen window (900 x 792, layer 0) in `CGWindowListCopyWindowInfo`. |
| R-05 | No focus on `show` and 5 updates | PASS (weak) | 7 states: `isActive`, `isKeyWindow`, `isMainWindow` always `false`. No `didBecomeActive`, `didBecomeKey` or `didBecomeMain` notification. The helper was never frontmost. |
| R-05 | Positive control of the focus detector | INCONCLUSIVE | An explicit `NSApp.activate` did not activate the app, because the screen was locked. Thus, the run does not prove that the detector can see a focus change. |
| R-05 | Exit when stdin closes | PASS | Exit code 0 after 25 ms. |
| R-02 | CSP header is enforced | PASS | `eval('6*7')` and `new Function` fail with `EvalError` ("Refused to evaluate a string as JavaScript ... script-src ace-app:"). |
| R-02 | Mermaid flowchart and sequence diagram | PASS | `mermaid@12.4.1`. 2 SVGs (`flowchart-v2`, `sequence`), 834 x 168 and 450 x 300. 0 Mermaid errors. 0 CSP violations at page load and during render. `r02-mermaid.png`. |
| R-02 | Mermaid without `style-src 'unsafe-inline'` | INFO | 71 `style-src-elem` and `style-src-attr` violations. The SVGs are broken (black shapes). `r02-mermaid-no-inline-style.png`. Thus, `'unsafe-inline'` for styles is necessary. |
| R-01 | `http` image, `127.0.0.1` | PASS | `naturalWidth = 64`. The server received the request. |
| R-01 | `http` image, qualified host name | PASS | `spike.localtest.me` (resolves to `127.0.0.1`). `naturalWidth = 64`. `currentSrc` stays `http:`. WebKit did not upgrade it to `https:`. |
| R-01 | Remote `http` and `https` images (optional) | PASS | `http://httpbin.org/image/png` and `https://httpbin.org/image/png`: `naturalWidth = 100`. `r01-images.png`. |
| R-01 | No `Referer` header | PASS | The local server received no `Referer` header. |
| R-01 | No CSP violation with the default policy | PASS | 0 violations. |
| R-01 | `block_remote_images: true` | PASS | The page loads again with the new header. All 4 remote images: `naturalWidth = 0`, 4 `img-src` violations, 0 requests to the local server. The local image still loads. `r01-blocked.png`. |
| R-01 | Control: bundle without the ATS key | INFO | `127.0.0.1`: loads (ATS does not apply to IP addresses). Qualified host and remote `http`: blocked. Remote `https`: loads. `r01-control-no-ats.png`. Thus, `NSAllowsArbitraryLoadsInWebContent` is necessary and sufficient. |
| Bonus | Relative local image through `ace-file:` | PASS | `img%20dir/local.png` becomes `ace-file:///.../img%20dir/local.png`. `naturalWidth = 40`. |
| Bonus | `ace-file:` refuses a file that is not an image | PASS | `notes.md`: `naturalWidth = 0`. The helper reported `file_refused`. |

Summary: 20 checks, 0 FAIL, 0 SKIP, 2 INCONCLUSIVE (one R-05 control, and its consequence).

## Findings for the product

1. **R-05**: Direct start with pipes operates. `Bundle.main`, `LSUIElement`, activation policy `accessory`, the window, `WKWebView`, the scheme handlers and `takeSnapshot` operate without LaunchServices. `orderFrontRegardless()` shows the window and does not activate the app. The stdin end-of-file stops the helper in less than 30 ms.
2. **R-05 limit**: The screen was locked during the run. A locked screen also prevents an explicit activation. Thus, the no-focus result is weak. Run `spike/run.sh` again when the screen is unlocked. The positive control must then show `PASS`.
3. **R-02**: `mermaid@12.4.1` (`dist/mermaid.min.js`) needs no `'unsafe-eval'`. The bundle contains `Function("return this")` (lodash global detection), but this code does not run in a browser, because `self` exists. Use `securityLevel: "strict"`. Do not use `"sandbox"`: it needs an `iframe`, and `frame-src 'none'` blocks it.
4. **R-02**: `style-src 'unsafe-inline'` is necessary. The ADR-010 statement is correct.
5. **Native to JS**: `callAsyncJavaScript` from the helper operates under `script-src ace-app:`. The page CSP does not block script that the native code injects. The helper can use it for `render` and `scroll`.
6. **R-01**: `NSAllowsArbitraryLoadsInWebContent` is necessary for `http` images from host names. A test with `127.0.0.1` only is not sufficient, because ATS does not apply to IP addresses. WebKit does not upgrade `http` images from an `ace-app:` page to `https`.
7. **R-01**: The CSP header from a `WKURLSchemeHandler` response (`HTTPURLResponse` with a `Content-Security-Policy` header field) is enforced. A `<meta>` element is not necessary.
8. **Relative image paths**: markdown-it gives encoded URLs (`img%20dir`). The renderer must decode the path one time before it makes the `ace-file:` URL. Otherwise the path is encoded two times (`%2520`) and the image does not load. The first run of the spike had this error.
9. **Build**: The Command Line Tools build shows two linker warnings (`search path '/Library/Developer/CommandLineTools/Developer/...' not found`). They have no effect.
