type Line = { kind: "add" | "remove" | "same" | "note"; old: number | null; now: number | null; text: string }
type Hunk = { title: string; lines: Line[] }
type File = { path: string; hunks: Hunk[] }

const EMPTY_END = "Tidak ada baris kosong di akhir berkas"
const HEADER = /^(diff --git |index |--- |new file mode |deleted file mode |$)/

/**
 * Reads a unified diff into numbered lines. Counting down each hunk keeps lines such as "--- x" inside a file intact.
 * Returns null when anything does not add up, because a review must never leave out a line.
 */
export function parseDiff(diff: string): File[] | null {
  const files: File[] = []
  let hunk: Hunk | null = null
  let before = ""
  let old = 0, now = 0, oldLeft = 0, newLeft = 0
  for (const line of diff.replace(/\n$/, "").split("\n")) {
    if (hunk && line[0] === "\\") { hunk.lines.push({ kind: "note", old: null, now: null, text: EMPTY_END }); continue }
    if (hunk && (oldLeft > 0 || newLeft > 0)) {
      const text = line.slice(1)
      if (line[0] === "+") { hunk.lines.push({ kind: "add", old: null, now: now++, text }); newLeft-- }
      else if (line[0] === "-") { hunk.lines.push({ kind: "remove", old: old++, now: null, text }); oldLeft-- }
      else if (line[0] === " " || line === "") { hunk.lines.push({ kind: "same", old: old++, now: now++, text }); oldLeft--; newLeft-- }
      else return null
      if (oldLeft < 0 || newLeft < 0) return null
      continue
    }
    const range = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$/.exec(line)
    if (range && files.length) {
      old = Number(range[1]); oldLeft = Number(range[2] ?? 1)
      now = Number(range[3]); newLeft = Number(range[4] ?? 1)
      hunk = { title: range[5], lines: [] }
      files[files.length - 1].hunks.push(hunk)
    } else if (line.startsWith("+++ ")) {
      const after = name(line)
      files.push({ path: after === "/dev/null" ? before : after, hunks: [] })
      hunk = null
    } else if (HEADER.test(line)) {
      if (line.startsWith("--- ")) before = name(line)
    } else return null
  }
  return files.length && !oldLeft && !newLeft ? files : null
}
const name = (line: string) => line.slice(4).split("\t")[0].replace(/^[ab]\//, "")

const MARK = { add: "+", remove: "−", same: "", note: "" }
const SPOKEN = { add: "ditambah: ", remove: "dihapus: ", same: "", note: "" }

export function Diff({ diff, files }: { diff: string; files: { path: string; added: number; removed: number; sensitive: boolean }[] }) {
  const parsed = parseDiff(diff)
  if (!parsed) return (
    <div className="diff">
      <p className="hint">Bentuk perubahan ini tidak biasa, jadi ditampilkan apa adanya.</p>
      <pre className="raw" tabIndex={0} aria-label="Perubahan kode">{diff}</pre>
    </div>
  )
  return (
    <div className="diff">
      {parsed.map(file => {
        const known = files.find(item => item.path === file.path)
        return (
          <figure key={file.path}>
            <figcaption>
              <code>{file.path}</code>
              {known && <span className="diff-count"><ins>+{known.added}</ins> <del>−{known.removed}</del><span className="visually-hidden"> baris ditambah dan dihapus</span></span>}
              {known?.sensitive && <span className="sensitive">Menyangkut login, pembayaran, atau hak akses. Periksa lebih teliti.</span>}
            </figcaption>
            <div className="diff-scroll" tabIndex={0} role="region" aria-label={"Perubahan di " + file.path}>
              <table>
                <thead className="visually-hidden"><tr><th scope="col">Baris lama</th><th scope="col">Baris baru</th><th scope="col">Tanda</th><th scope="col">Isi</th></tr></thead>
                {file.hunks.map((hunk, index) => (
                  <tbody key={index}>
                    {(index > 0 || hunk.title) && <tr className="hunk"><td colSpan={3} aria-hidden="true" /><td>{hunk.title || "Bagian berikutnya"}</td></tr>}
                    {hunk.lines.map((line, at) => (
                      <tr key={at} className={line.kind}>
                        <td className="line-no">{line.old}</td><td className="line-no">{line.now}</td>
                        <td className="line-mark" aria-hidden="true">{MARK[line.kind]}</td>
                        <td className="line-text"><span className="visually-hidden">{SPOKEN[line.kind]}</span>{line.text || " "}</td>
                      </tr>
                    ))}
                  </tbody>
                ))}
              </table>
            </div>
          </figure>
        )
      })}
    </div>
  )
}
