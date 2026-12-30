// Where a press on a notice leads: here a test says it itself, in the notice's hints
pragma Singleton
import QtQuick
import tgos.pc

QtObject {
    function to(note: var): string { return note.hints?.way ?? "" }
    function go(way: string): bool { Pc.note("go", way); return way !== "drive gone" }
    function expect(program: string): void { Pc.note("expect", program) }
}
