import SwiftUI

@main
struct RecapApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var state = AppState.shared
    @StateObject private var session = LiveSession.shared

    private var isFinishing: Bool {
        if case .finishing = session.phase { return true }
        return false
    }

    var body: some Scene {
        MenuBarExtra {
            PopoverView()
                .environmentObject(state)
        } label: {
            // Stesso glifo dell'icona app; varianti per registrazione/elaborazione.
            Image(systemName: session.isActive
                ? "record.circle"
                : (state.currentJob == nil && !isFinishing ? "waveform" : "waveform.badge.microphone"))
                .symbolEffect(.pulse, isActive: session.isActive || isFinishing || state.currentJob != nil)
        }
        .menuBarExtraStyle(.window)

        Settings {
            SettingsView()
                .environmentObject(state)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    /// Durata dei flag di collaudo --test-record-*: RECAP_TEST_SECONDS (default 15).
    static var testSeconds: UInt64 {
        UInt64(ProcessInfo.processInfo.environment["RECAP_TEST_SECONDS"] ?? "") ?? 15
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        if ScreenshotRenderer.runIfRequested() { return }
        AppState.shared.onLaunch()
        Onboarding.showIfNeeded()
        // Debug: rigenera le note da una trascrizione esistente.
        if let idx = CommandLine.arguments.firstIndex(of: "--regen-notes"),
           CommandLine.arguments.count > idx + 1 {
            let path = CommandLine.arguments[idx + 1]
            AppState.shared.regenerateNotes(transcriptPath: path)
        }
        // Debug: ritenta un file specifico ignorando il registro.
        if let idx = CommandLine.arguments.firstIndex(of: "--process"),
           CommandLine.arguments.count > idx + 1 {
            AppState.shared.enqueue(URL(fileURLWithPath: CommandLine.arguments[idx + 1]), force: true)
        }
        // Flag di collaudo: registra qualche secondo e ferma da solo.
        if CommandLine.arguments.contains("--test-record-audio") {
            Task { @MainActor in
                await LiveSession.shared.start(mode: .audioOnly)
                try? await Task.sleep(nanoseconds: Self.testSeconds * 1_000_000_000)
                await LiveSession.shared.stop()
            }
        }
        if CommandLine.arguments.contains("--test-record-video") {
            Task { @MainActor in
                await LiveSession.shared.start(mode: .video)
                try? await Task.sleep(nanoseconds: Self.testSeconds * 1_000_000_000)
                await LiveSession.shared.stop()
            }
        }
        // Collaudo della modalità live senza call: vedi LiveDebug.
        LiveDebug.runIfRequested()
    }

    func applicationWillTerminate(_ notification: Notification) {
        // Lo stato del monitoraggio resta in UserDefaults: se era attivo,
        // riparte al prossimo avvio senza toccare la preferenza.
    }
}
