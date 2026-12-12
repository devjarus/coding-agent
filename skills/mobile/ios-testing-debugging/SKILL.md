---
name: ios-testing-debugging
description: Test and debug iOS apps with the project’s Xcode toolchain, XCTest, Swift Testing and XCUITest. Use for simulator workflows, screenshots, and failure diagnosis.
---

# iOS Testing & Debugging

Testing and debugging iOS apps using MCP servers (XcodeBuildMCP + ios-simulator-mcp), Xcode CLI tools, and test frameworks.

## When to Apply

- Building and testing iOS apps
- Managing iOS simulators (boot, install, launch, screenshot)
- Writing XCTest or Swift Testing unit tests
- Writing XCUITest UI automation tests
- Debugging crashes, memory leaks, layout issues
- Verifying UI flows on simulator

## Optional interactive tools

Run the project’s Xcode test command and use `xcrun simctl` for simulator inspection. When the host supplies these optional MCP servers, discover their available tools before use:

### XcodeBuildMCP (`mcp__xcodebuild__*`)

The primary tool for building, testing, and debugging:

- **Build**: `xcodebuild_build` — build project/workspace for simulator or device
- **Test**: `xcodebuild_test` — run unit and UI test suites
- **Debug**: `xcodebuild_debug` — attach LLDB, set breakpoints, inspect variables
- **Resolve errors**: build errors include fix suggestions; iterate automatically

### ios-simulator-mcp (`mcp__ios-simulator__*`)

Simulator control and UI interaction:

- **Screenshots**: `screenshot` — capture current simulator screen
- **UI inspection**: `ui_describe_all` — get accessibility tree of entire screen
- **Tap**: `ui_tap` — tap at coordinates or element
- **Type**: `ui_type` — input text into focused field
- **Swipe**: `ui_swipe` — swipe gestures
- **Point inspection**: `ui_describe_point` — get element at coordinates
- **View**: `ui_view` — compressed screenshot as base64
- **Video**: `record_video` / `stop_recording` — capture interaction videos
- **App lifecycle**: `install_app`, `launch_app` — install and launch on simulator

## Testing Workflow

### For Developer, review/prove kinds

1. Run the project's `xcodebuild test` command against the selected simulator.
2. Use XCUITest to perform the changed interaction and assert its visible result.
3. Capture the failing state with an XCTest attachment or `xcrun simctl io`.
4. Shut down only a simulator you started for this task.

### For Developer, build kind

1. **Unit tests first** (TDD):
   - XCTest: `XCTAssertEqual`, `XCTAssertTrue`, `XCTAssertThrowsError`
   - Swift Testing (Xcode 16+/Swift 6 toolchain): `@Test`, `#expect`, `#require`,
     `@Suite`; check the project's toolchain and deployment targets rather than
     assuming the test framework is tied to one iOS minimum
   - Test ViewModels and business logic — not view hierarchy
   - Mock dependencies via protocol conformance

2. **UI tests for critical flows**:
   - XCUITest: `XCUIApplication().launch()`, query by accessibility identifier
   - Interact: `.tap()`, `.typeText()`, `.swipeUp()`
   - Assert: `.exists`, `.waitForExistence(timeout:)`

3. **Build and run** — use the project’s Xcode scheme and destination

## CLI Commands (rules/cli-fallback.md)

Use the scheme and simulator selected for the project:

```bash
# List simulators
xcrun simctl list devices available

# Boot and install
xcrun simctl boot "iPhone 16"
xcrun simctl install booted ./build/MyApp.app
xcrun simctl launch booted com.example.MyApp

# Screenshot
xcrun simctl io booted screenshot /tmp/screen.png

# Build and test
xcodebuild test -scheme MyApp -sdk iphonesimulator \
  -destination 'platform=iOS Simulator,name=iPhone 16'

# Clean up
xcrun simctl shutdown "iPhone 16"
```

## Debugging (rules/debugging.md)

- **XcodeBuildMCP LLDB** — attach debugger, set breakpoints, inspect variables via MCP
- **Console.app** — filter by app process for os_log/print output
- **Instruments** — Time Profiler, Allocations, Leaks, Network
- **Memory Graph** — detect retain cycles and leaks

## Rules

1. **Use the project test command** — interactive tools can help localize a failure
2. **Always clean up simulators** — shutdown after testing to free resources
3. **Use accessibility identifiers** — not labels for element queries (labels change with localization)
4. **Test on multiple sizes** — iPhone SE, iPhone 16, iPad
5. **Mock network in unit tests** — use URLProtocol stubbing, not real API calls
6. **Screenshot on failure** — capture simulator state for debugging
7. **Never hardcode simulator UDIDs** — query by name/type

## Version-sensitive guidance

Verified 2026-12-11 against Apple's Swift Testing and Xcode requirements
documentation. Re-check by 2027-03-11 or before adopting a newer toolchain.

- https://developer.apple.com/xcode/swift-testing/
- https://developer.apple.com/xcode/system-requirements/
