import Foundation

/// Organizzazione della cartella di output: una cartella per call, raggruppate
/// per mese, rinominate con il titolo delle note quando sono pronte.
///
///   output/
///     2026-12/
///       2026-12-03 10.17 — Rilascio dell'assistente in produzione/
///         Call 2026-12-03 10.17.m4a, …_notes.md, …_transcript.txt
///         assets/slides/ · assets/screenshots/ · assets/marked/ · assets/clips/
enum CallFolders {
    static let titleSeparator = " — "

    private static let monthFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM"
        return f
    }()

    private static let stampFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH.mm"
        return f
    }()

    static func stamp(_ date: Date) -> String { stampFormatter.string(from: date) }

    /// output/<yyyy-MM>
    static func monthFolder(for date: Date) -> URL {
        AppSettings.outputFolder.appendingPathComponent(monthFormatter.string(from: date), isDirectory: true)
    }

    /// Cartella nuova e libera: "<name>", poi "<name> (2)", "<name> (3)"…
    static func freeFolder(named name: String, in parent: URL) -> URL {
        let fm = FileManager.default
        var candidate = parent.appendingPathComponent(name, isDirectory: true)
        var n = 2
        while fm.fileExists(atPath: candidate.path) {
            candidate = parent.appendingPathComponent("\(name) (\(n))", isDirectory: true)
            n += 1
        }
        return candidate
    }

    /// Titolo dalla prima intestazione "# …" delle note, ripulito per il
    /// file system. Nil se non c'è o se è solo il nome della call.
    static func title(fromNotes notes: String, ignoring baseName: String) -> String? {
        guard let line = notes.split(separator: "\n", omittingEmptySubsequences: true)
            .first(where: { $0.hasPrefix("# ") }) else { return nil }
        var title = String(line.dropFirst(2))
        // Intestazione generica delle vecchie note ("Notes — <nome>"): non è un titolo.
        if title.hasPrefix("Notes — ") || title.hasPrefix("Note — ") { return nil }
        // Il nome della call ripetuto in testa ("Registrazione 09.40: …") è già nella cartella.
        if !baseName.isEmpty, title.lowercased().hasPrefix(baseName.lowercased()) {
            title = String(title.dropFirst(baseName.count))
                .trimmingCharacters(in: .whitespaces.union(CharacterSet(charactersIn: ":-—–")))
        }
        // Via la data tra parentesi in coda: è già nel nome della cartella.
        if let range = title.range(of: #"\s*\([^()]*\d{4}[^()]*\)\s*$"#, options: .regularExpression) {
            title.removeSubrange(range)
        }
        title = title
            .replacingOccurrences(of: #"[*`]"#, with: "", options: .regularExpression)   // markdown
            .replacingOccurrences(of: "_", with: " ")
            .replacingOccurrences(of: #"["“”«»]"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"\s*:\s+"#, with: " - ", options: .regularExpression)
            .replacingOccurrences(of: #"[/\\?<>|\x00-\x1F]"#, with: "-", options: .regularExpression)
            .replacingOccurrences(of: ":", with: "∶")   // "MOSA::CO": il ':' vero il Finder lo mostra come '/' 
            .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines.union(CharacterSet(charactersIn: ".-—,;")))
        if title.hasPrefix(".") { title.removeFirst() }
        guard !title.isEmpty, title != baseName else { return nil }
        let limit = 60
        if title.count > limit {
            let cut = String(title.prefix(limit))
            // Meglio fermarsi a una virgola (fine di un concetto), poi a uno spazio.
            if let comma = cut.range(of: ",", options: .backwards),
               cut.distance(from: cut.startIndex, to: comma.lowerBound) >= 25 {
                title = String(cut[..<comma.lowerBound])
            } else if let space = cut.lastIndex(of: " "), cut.distance(from: cut.startIndex, to: space) > 30 {
                title = String(cut[..<space])
            } else {
                title = cut
            }
            // Niente articoli o congiunzioni penzolanti in coda ("… e", "… della").
            let dangling: Set<String> = ["e", "ed", "o", "di", "del", "della", "dei", "delle", "degli",
                                         "con", "per", "a", "al", "il", "la", "lo", "i", "le", "gli",
                                         "un", "una", "in", "su", "da", "the", "and", "of", "to", "for", "with"]
            var words = title.split(separator: " ").map(String.init)
            while let last = words.last, words.count > 3, dangling.contains(last.lowercased()) { words.removeLast() }
            title = words.joined(separator: " ")
                .trimmingCharacters(in: .whitespaces.union(CharacterSet(charactersIn: ",;-—")))
        }
        return title
    }

    /// Rinomina la cartella in "<nome attuale> — <titolo>". Restituisce la
    /// nuova URL, o quella vecchia se non c'è titolo o lo spostamento fallisce.
    static func renameWithTitle(_ folder: URL, notes: String, baseName: String) -> URL {
        let current = folder.lastPathComponent
        guard !current.contains(titleSeparator),
              let title = title(fromNotes: notes, ignoring: baseName) else { return folder }
        let target = freeFolder(named: current + titleSeparator + title,
                                in: folder.deletingLastPathComponent())
        do {
            try FileManager.default.moveItem(at: folder, to: target)
            appLog("📁 \(target.lastPathComponent)")
            return target
        } catch {
            appLog("⚠️ Could not rename the call folder: \(error.localizedDescription)")
            return folder
        }
    }

    /// Sottocartella degli asset per tipo di cattura (relativa alla call).
    static func assetSubpath(for kind: Capture.Kind) -> String {
        switch kind {
        case .auto: return "assets/slides"
        case .manual: return "assets/screenshots"
        case .mark: return "assets/marked"
        case .clip: return "assets/clips"
        }
    }
}
